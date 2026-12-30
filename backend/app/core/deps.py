"""FastAPI 依赖：数据库会话、登录用户、权限点、API Key。"""

from __future__ import annotations

import hashlib
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.clock import now_str
from app.core.security import decode_token, is_token_revoked
from app.core.sql import all_rows, one_row, run
from app.models.database import create_session


def get_db():
    """每请求一个会话：正常返回时提交，异常回滚。"""
    db = create_session()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_user(db: Session, user_id) -> dict | None:
    return one_row(
        db,
        """SELECT u.*, r.code AS role_code, r.name AS role_name
           FROM sys_user u JOIN sys_role r ON u.role_id = r.id WHERE u.id = ?""",
        user_id,
    )


def get_user_permissions(db: Session, user: dict) -> list[str]:
    if user["role_code"] == "sys_admin":
        return [r["code"] for r in all_rows(db, "SELECT code FROM sys_permission")]
    return [
        r["code"]
        for r in all_rows(
            db,
            """SELECT p.code FROM sys_permission p
               JOIN sys_role_permission rp ON rp.permission_id = p.id
               WHERE rp.role_id = ?""",
            user["role_id"],
        )
    ]


def _attach(db: Session, request: Request, user: dict) -> dict:
    user["permissions"] = get_user_permissions(db, user)
    m = user.get("managed_dept_ids")
    user["managed_depts"] = [int(x) for x in str(m).split(",") if x.strip()] if m else None
    request.state.user = user
    return user


def _bearer(request: Request) -> str:
    auth = request.headers.get("authorization", "") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def get_current_user(request: Request, db: Session = Depends(get_db)) -> dict:
    token = _bearer(request)
    if not token:
        raise HTTPException(status_code=401, detail="未登录")
    payload = decode_token(token)
    if not payload or "id" not in payload:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    if is_token_revoked(payload.get("jti")):
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    user = load_user(db, payload.get("id"))
    if not user:
        raise HTTPException(status_code=401, detail="账号不存在")
    if int(payload.get("epoch") or 0) != int(user.get("token_epoch") or 0):
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    if not user["status"]:
        raise HTTPException(status_code=401, detail="账号已被禁用")
    return _attach(db, request, user)


def require_perm(code: str) -> Callable[[dict], dict]:
    """权限点校验：sys_admin 直通。"""

    def checker(user: dict = Depends(get_current_user)) -> dict:
        if user["role_code"] == "sys_admin" or code in user["permissions"]:
            return user
        raise HTTPException(status_code=403, detail="当前角色无权限执行该操作")

    return checker


def api_key(request: Request, db: Session = Depends(get_db)) -> dict:
    """服务间凭据校验：X-API-Key → SHA-256 比对。"""
    raw = request.headers.get("x-api-key")
    if not raw:
        raise HTTPException(status_code=401, detail="缺少 X-API-Key")
    key_hash = hashlib.sha256(str(raw).encode("utf-8")).hexdigest()
    row = one_row(db, "SELECT * FROM api_key WHERE key_hash = ?", key_hash)
    if not row or not row["enabled"]:
        raise HTTPException(status_code=401, detail="API Key 无效或已停用")
    info = {
        "id": row["id"],
        "name": row["name"],
        "scopes": [s for s in str(row["scopes"] or "").split(",") if s],
    }
    run(db, "UPDATE api_key SET last_used_at = ? WHERE id = ?", now_str(), row["id"])
    request.state.api_key = info
    return info


def require_scope(scope: str) -> Callable[[dict], dict]:
    def checker(key: dict = Depends(api_key)) -> dict:
        if scope in key["scopes"]:
            return key
        raise HTTPException(status_code=403, detail="API Key 无该操作权限")

    return checker
