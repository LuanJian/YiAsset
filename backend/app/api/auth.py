"""认证：登录（连续 5 次失败锁定 10 分钟）、登出、当前用户、改密、个人资料。"""

from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime, timedelta

from fastapi import APIRouter, Body, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.clock import FMT_DT, now_str
from app.core.config import get_config
from app.core.deps import _bearer, get_current_user, get_db, get_user_permissions
from app.core.respond import BizError, ok
from app.core.security import create_access_token, hash_password, revoke_token, verify_password
from app.core.sql import insert, one_row, run

router = APIRouter()

LOCK_ATTEMPTS = 5
LOCK_MINUTES = 10

# 单 IP 登录失败限流（防分布式/字典爆破；单进程内存实现，阈值高于账号锁定，避免影响正常用户）
IP_MAX_FAILS = 20
IP_WINDOW_SECONDS = 600
_IP_FAILS: dict[str, deque[float]] = {}
_IP_LOCK = threading.Lock()
_DUMMY_HASH = hash_password("timing-guard-not-a-real-password")


def _ip_limited(ip: str) -> bool:
    now = time.time()
    with _IP_LOCK:
        q = _IP_FAILS.get(ip)
        if not q:
            return False
        while q and now - q[0] > IP_WINDOW_SECONDS:
            q.popleft()
        if not q:
            _IP_FAILS.pop(ip, None)
            return False
        return len(q) >= IP_MAX_FAILS


def _record_ip_fail(ip: str) -> None:
    now = time.time()
    with _IP_LOCK:
        q = _IP_FAILS.setdefault(ip, deque())
        q.append(now)
        while q and now - q[0] > IP_WINDOW_SECONDS:
            q.popleft()
        if len(_IP_FAILS) > 5000:  # 防止内存被大量伪造来源 IP 撑爆
            for key in list(_IP_FAILS)[:1000]:
                _IP_FAILS.pop(key, None)


def _clear_ip_fail(ip: str) -> None:
    with _IP_LOCK:
        _IP_FAILS.pop(ip, None)


def _public_user(db: Session, u: dict) -> dict:
    return {
        "id": u["id"],
        "username": u["username"],
        "real_name": u["real_name"],
        "employee_no": u["employee_no"],
        "email": u["email"],
        "phone": u["phone"],
        "dept_id": u["dept_id"],
        "role_code": u["role_code"],
        "role_name": u["role_name"],
        "permissions": get_user_permissions(db, u),
    }


@router.post("/login")
def login(request: Request, response: Response, payload: dict = Body(default={}), db: Session = Depends(get_db)):
    username = payload.get("username")
    password = payload.get("password")
    if not username or not password:
        raise BizError("请输入用户名和密码")
    client_ip = request.client.host if request.client else "unknown"
    if _ip_limited(client_ip):
        raise BizError("登录尝试过于频繁，请稍后再试")
    u = one_row(
        db,
        """SELECT u.*, r.code AS role_code, r.name AS role_name
           FROM sys_user u JOIN sys_role r ON u.role_id = r.id WHERE u.username = ?""",
        str(username),
    )
    if not u:
        # 账号不存在也做一次 bcrypt 比对，避免通过响应耗时枚举用户名
        verify_password(str(password), _DUMMY_HASH)
        _record_ip_fail(client_ip)
        raise BizError("用户名或密码错误")
    now = now_str()
    locked = bool(u["locked_until"] and u["locked_until"] > now)
    if verify_password(str(password), u["password_hash"]):
        if locked:
            raise BizError(f"账号已锁定（连续失败过多），请于 {u['locked_until']} 后重试")
        if not u["status"]:
            raise BizError("账号已被禁用，请联系系统管理员")
        if (u["failed_attempts"] or 0) > 0 or u["locked_until"]:
            run(db, "UPDATE sys_user SET failed_attempts = 0, locked_until = NULL WHERE id = ?", u["id"])
        run(db, "UPDATE sys_user SET last_login_at = ? WHERE id = ?", now, u["id"])
        _clear_ip_fail(client_ip)
        token = create_access_token(u["id"], u.get("token_epoch") or 0)
        # 额外下发 HttpOnly Cookie，仅用于 <img>/<a> 访问 /uploads 下的附件与盘点照片（API 仍只认 Bearer）
        response.set_cookie(
            "ams_token", token, max_age=get_config().jwt_expire_minutes * 60,
            httponly=True, samesite="lax", path="/",
            secure=(request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"),
        )
        return ok({"token": token, "user": _public_user(db, u)})

    # 密码错误：统一提示（不暴露账号是否存在 / 剩余次数）；锁定期内不再累加
    if locked:
        _record_ip_fail(client_ip)
        raise BizError("用户名或密码错误")
    _record_ip_fail(client_ip)
    attempts = int(u["failed_attempts"] or 0) + 1
    locked_now = attempts >= LOCK_ATTEMPTS
    locked_until = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).strftime(FMT_DT) if locked_now else None
    run(db, "UPDATE sys_user SET failed_attempts = ?, locked_until = ? WHERE id = ?", attempts, locked_until, u["id"])
    try:
        insert(
            db,
            """INSERT INTO sys_log (user_id, username, module, action, method, path, detail, ip, user_agent, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            u["id"], u["username"], "认证", "LOGIN_FAIL", "POST", "/api/auth/login",
            f"密码连续错误 {attempts} 次，账号已锁定 {LOCK_MINUTES} 分钟" if locked_now else f"密码错误（第 {attempts} 次失败）",
            request.client.host if request.client else None,
            (request.headers.get("user-agent") or "")[:200], now_str(),
        )
    except Exception:  # noqa: BLE001  日志失败不影响主流程
        pass
    db.commit()  # 失败计数与留痕需落库（与旧版逐条自动提交一致）
    raise BizError("用户名或密码错误")


@router.post("/logout")
def logout(request: Request, response: Response, user: dict = Depends(get_current_user)):
    """登出：把当前令牌 jti 加入黑名单（单进程内存表，至过期失效），并清除上传文件访问 Cookie。"""
    revoke_token(_bearer(request))
    response.delete_cookie("ams_token", path="/")
    return ok()


@router.get("/me")
def me(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    u = one_row(
        db,
        """SELECT u.*, d.name AS dept_name, r.code AS role_code, r.name AS role_name
           FROM sys_user u LEFT JOIN sys_dept d ON u.dept_id = d.id
           JOIN sys_role r ON u.role_id = r.id WHERE u.id = ?""",
        user["id"],
    )
    return ok(_public_user(db, u))


@router.put("/password")
def change_password(
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    old_password = payload.get("old_password")
    new_password = payload.get("new_password")
    if not old_password or not new_password:
        raise BizError("请填写完整")
    new_password = str(new_password)
    if len(new_password) < 8 or not any(c.isalpha() for c in new_password) or not any(c.isdigit() for c in new_password):
        raise BizError("新密码至少 8 位，且须同时包含字母和数字")
    if len(new_password.encode("utf-8")) > 72:
        raise BizError("新密码过长（最多 72 字节）")
    u = one_row(db, "SELECT * FROM sys_user WHERE id = ?", user["id"])
    if not verify_password(str(old_password), u["password_hash"]):
        raise BizError("原密码不正确")
    run(
        db,
        "UPDATE sys_user SET password_hash = ?, token_epoch = COALESCE(token_epoch, 0) + 1, updated_at = ? WHERE id = ?",
        hash_password(new_password), now_str(), u["id"],
    )
    return ok()


@router.put("/profile")
def update_profile(
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    real_name = payload.get("real_name")
    if not real_name:
        raise BizError("姓名不能为空")
    run(
        db,
        "UPDATE sys_user SET real_name = ?, email = ?, phone = ?, updated_at = ? WHERE id = ?",
        real_name, payload.get("email") or None, payload.get("phone") or None, now_str(), user["id"],
    )
    return ok()
