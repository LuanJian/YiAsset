"""系统管理：API Key、系统设置、组织架构、用户、备份、角色权限、分类、区域、公告、操作日志。"""

from __future__ import annotations

import hashlib
import re
import secrets
from urllib.parse import urlsplit

from fastapi import APIRouter, Body, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from app.core.clock import now_str
from app.core.deps import get_current_user, get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, parse_int, path_id, to_number
from app.core.security import hash_password
from app.core.sql import all_rows, insert, one_row, run
from app.services.backup import create_backup, list_backups
from app.services.excel import build_xlsx, read_xlsx_rows, xlsx_response
from app.services.im import send_im_test, validate_webhook_url
from app.services.mail import send_mail_test
from app.services.settings import get_settings, set_settings
from app.api.inventory import create_user_inventory

router = APIRouter()

SETTING_KEYS = [
    "im_type", "im_webhook_url", "im_webhook_secret", "approval_multi_level",
    "mail_enabled", "smtp_host", "smtp_port", "smtp_user", "smtp_pass", "smtp_from",
    "ams_push_to_yidesk", "yidesk_base_url", "yidesk_api_key",
]

# 敏感配置：读取时只返回掩码，写入时留空/掩码表示保持原值不变
SECRET_KEYS = {"im_webhook_secret", "smtp_pass", "yidesk_api_key"}
SECRET_MASK = "******"


def _check_password(pw) -> None:
    if not pw or len(str(pw)) < 8 or not any(c.isalpha() for c in str(pw)) or not any(c.isdigit() for c in str(pw)):
        raise BizError("密码至少 8 位，且须同时包含字母和数字")
    if len(str(pw).encode("utf-8")) > 72:
        raise BizError("密码过长（最多 72 字节）")


# ============ API Key 管理（服务间凭据，打通规范 §4.3） ============


@router.get("/api-keys")
def list_api_keys(user: dict = Depends(require_perm("setting:manage")), db: Session = Depends(get_db)):
    # 只返回元数据与哈希前 8 位供辨识，绝不返回完整哈希/明文
    rows = all_rows(
        db,
        """SELECT id, name, scopes, enabled, created_at, last_used_at, substr(key_hash, 1, 8) AS key_hint
           FROM api_key ORDER BY id DESC""",
    )
    return ok(rows)


@router.post("/api-keys")
def create_api_key(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("setting:manage")),
    db: Session = Depends(get_db),
):
    name = payload.get("name")
    if not name:
        raise BizError("请填写 Key 名称")
    scope_list = [s.strip() for s in str(payload.get("scopes") or "asset:read").split(",") if s.strip()]
    allowed = ["asset:read"]
    for s in scope_list:
        if s not in allowed:
            raise BizError(f"不支持的作用域：{s}（可用：{', '.join(allowed)}）")
    plain = "ams_" + secrets.token_hex(32)
    key_hash = hashlib.sha256(plain.encode("utf-8")).hexdigest()
    kid = insert(
        db,
        "INSERT INTO api_key (name, key_hash, scopes, enabled, created_at) VALUES (?,?,?,1,?)",
        name, key_hash, ",".join(scope_list), now_str(),
    )
    return ok({"id": kid, "key": plain})


@router.delete("/api-keys/{key_id}")
def delete_api_key(key_id: str, user: dict = Depends(require_perm("setting:manage")), db: Session = Depends(get_db)):
    if not one_row(db, "SELECT id FROM api_key WHERE id = ?", path_id(key_id)):
        raise BizError("Key 不存在")
    run(db, "DELETE FROM api_key WHERE id = ?", path_id(key_id))
    return ok()


@router.put("/api-keys/{key_id}/toggle")
def toggle_api_key(key_id: str, user: dict = Depends(require_perm("setting:manage")), db: Session = Depends(get_db)):
    k = one_row(db, "SELECT * FROM api_key WHERE id = ?", path_id(key_id))
    if not k:
        raise BizError("Key 不存在")
    run(db, "UPDATE api_key SET enabled = ? WHERE id = ?", 0 if k["enabled"] else 1, k["id"])
    return ok()


# ============ 系统设置（IM 推送 / 邮件 / 审批开关） ============


@router.get("/settings")
def get_sys_settings(user: dict = Depends(require_perm("setting:manage")), db: Session = Depends(get_db)):
    cfg = get_settings(db)

    def secret(key: str) -> str:
        return SECRET_MASK if cfg.get(key) else ""

    return ok({
        "im_type": cfg.get("im_type") or "off",
        "im_webhook_url": cfg.get("im_webhook_url") or "",
        "im_webhook_secret": secret("im_webhook_secret"),
        "approval_multi_level": "on" if cfg.get("approval_multi_level") == "on" else "off",
        "mail_enabled": cfg.get("mail_enabled") or "off",
        "smtp_host": cfg.get("smtp_host") or "",
        "smtp_port": cfg.get("smtp_port") or "465",
        "smtp_user": cfg.get("smtp_user") or "",
        "smtp_pass": secret("smtp_pass"),
        "smtp_from": cfg.get("smtp_from") or "",
        "ams_push_to_yidesk": "on" if cfg.get("ams_push_to_yidesk") == "on" else "off",
        "yidesk_base_url": cfg.get("yidesk_base_url") or "",
        "yidesk_api_key": secret("yidesk_api_key"),
    })


@router.put("/settings")
def put_sys_settings(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("setting:manage")),
    db: Session = Depends(get_db),
):
    body = payload
    entries: dict[str, str] = {}
    for key in SETTING_KEYS:
        if key not in body:
            continue
        val = "" if body[key] is None else str(body[key])
        if key in SECRET_KEYS and val in ("", SECRET_MASK):
            continue  # 留空 / 掩码：保持原值不变
        entries[key] = val
    current = get_settings(db)
    im_type = entries.get("im_type", current.get("im_type") or "off")
    if im_type != "off" and not entries.get("im_webhook_url", current.get("im_webhook_url")):
        raise BizError("启用 IM 推送时必须填写 Webhook 地址")
    url = entries.get("im_webhook_url", current.get("im_webhook_url"))
    if url and (im_type != "off" or "im_webhook_url" in entries):
        validate_webhook_url(url)
    yidesk_url = entries.get("yidesk_base_url", current.get("yidesk_base_url"))
    if yidesk_url:
        try:
            parsed = urlsplit(str(yidesk_url))
        except ValueError:
            raise BizError("YiDesk 地址格式不正确")
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise BizError("YiDesk 地址须为 http:// 或 https:// 开头的完整地址")
    if entries.get("smtp_port") not in (None, ""):
        try:
            port = int(str(entries["smtp_port"]).strip())
        except ValueError:
            port = -1
        if port < 1 or port > 65535:
            raise BizError("SMTP 端口必须为 1-65535 的整数")
    set_settings(db, entries)
    return ok()


@router.post("/settings/im-test")
def im_test(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("setting:manage")),
    db: Session = Depends(get_db),
):
    im_type = payload.get("im_type")
    if im_type not in ("wecom", "dingtalk", "feishu"):
        raise BizError("请选择推送平台")
    if not payload.get("im_webhook_url"):
        raise BizError("请填写 Webhook 地址")
    secret = payload.get("im_webhook_secret")
    if not secret or secret == SECRET_MASK:
        secret = get_settings(db).get("im_webhook_secret") or None
    return ok(send_im_test(im_type, payload.get("im_webhook_url"), secret))


@router.post("/settings/mail-test")
def mail_test(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("setting:manage")),
    db: Session = Depends(get_db),
):
    return ok(send_mail_test(db, payload.get("to")))


# ============ 组织架构 ============


@router.get("/depts")
def list_depts(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = all_rows(
        db,
        """SELECT d.*, lu.real_name AS leader_user_name,
           (SELECT COUNT(*) FROM sys_user u WHERE u.dept_id = d.id AND u.status = 1) AS user_count,
           (SELECT COUNT(*) FROM asset a WHERE a.dept_id = d.id AND a.status != 'scrapped') AS asset_count
           FROM sys_dept d LEFT JOIN sys_user lu ON d.leader_user_id = lu.id ORDER BY d.sort, d.id""",
    )
    by_id: dict[int, dict] = {}
    tree: list[dict] = []
    for row in rows:
        row["children"] = []
        by_id[row["id"]] = row
    for row in rows:
        if row["parent_id"] and row["parent_id"] in by_id:
            by_id[row["parent_id"]]["children"].append(row)
        else:
            tree.append(row)
    return ok(tree)


def _resolve_leader_id(db: Session, leader_user_id) -> int | None:
    if not leader_user_id:
        return None
    u = one_row(db, "SELECT id FROM sys_user WHERE id = ? AND status = 1", leader_user_id)
    if not u:
        raise BizError("部门负责人不存在或已禁用")
    return u["id"]


@router.post("/depts")
def create_dept(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("dept:manage")),
    db: Session = Depends(get_db),
):
    name = payload.get("name")
    parent_id = payload.get("parent_id")
    if not name:
        raise BizError("部门名称不能为空")
    if parent_id:
        if not one_row(db, "SELECT id FROM sys_dept WHERE id = ?", parent_id):
            raise BizError("上级部门不存在")
    leader_id = _resolve_leader_id(db, payload.get("leader_user_id"))
    did = insert(
        db,
        "INSERT INTO sys_dept (name, parent_id, leader, leader_user_id, sort, status, created_at) VALUES (?,?,?,?,?,?,?)",
        name, parent_id or None, payload.get("leader") or None, leader_id,
        payload.get("sort") or 0, 0 if payload.get("status") == 0 else 1, now_str(),
    )
    return ok({"id": did})


@router.put("/depts/{dept_id}")
def update_dept(
    dept_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("dept:manage")),
    db: Session = Depends(get_db),
):
    name = payload.get("name")
    parent_id = payload.get("parent_id")
    if not name:
        raise BizError("部门名称不能为空")
    did = path_id(dept_id)
    if parent_id not in (None, ""):
        pid = to_number(parent_id)
        if pid is None or not float(pid).is_integer():
            raise BizError("上级部门不存在")
        pid = int(pid)
        if pid == did:
            raise BizError("上级部门不能是自身")
        cur: int | None = pid
        while cur is not None:
            if cur == did:
                raise BizError("上级部门不能是自身的下级部门")
            row = one_row(db, "SELECT parent_id FROM sys_dept WHERE id = ?", cur)
            if not row:
                raise BizError("上级部门不存在")
            cur = row["parent_id"]
        parent_id = pid
    else:
        parent_id = None
    leader_id = _resolve_leader_id(db, payload.get("leader_user_id"))
    run(
        db,
        "UPDATE sys_dept SET name = ?, parent_id = ?, leader = ?, leader_user_id = ?, sort = ?, status = ? WHERE id = ?",
        name, parent_id, payload.get("leader") or None, leader_id,
        payload.get("sort") or 0, 0 if payload.get("status") == 0 else 1, did,
    )
    return ok()


@router.delete("/depts/{dept_id}")
def delete_dept(dept_id: str, user: dict = Depends(require_perm("dept:manage")), db: Session = Depends(get_db)):
    did = path_id(dept_id)
    if one_row(db, "SELECT id FROM sys_dept WHERE parent_id = ? LIMIT 1", did):
        raise BizError("存在下级部门，无法删除")
    if one_row(db, "SELECT id FROM sys_user WHERE dept_id = ? LIMIT 1", did):
        raise BizError("部门下仍有用户，无法删除")
    if one_row(db, "SELECT id FROM asset WHERE dept_id = ? AND status != 'scrapped' LIMIT 1", did):
        raise BizError("部门下仍有资产，无法删除")
    run(db, "DELETE FROM sys_dept WHERE id = ?", did)
    return ok()


# ============ 用户管理 ============


@router.get("/users/options")
def user_options(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """用户精简选项（登录即可用，供调拨/转移等下拉选择）。"""
    rows = all_rows(
        db,
        """SELECT u.id, u.real_name, d.name AS dept_name FROM sys_user u
           LEFT JOIN sys_dept d ON u.dept_id = d.id WHERE u.status = 1 ORDER BY u.real_name""",
    )
    return ok(rows)


def _clean_managed_depts(db: Session, raw) -> str | None:
    if raw is None or raw == "":
        return None
    items = raw if isinstance(raw, list) else str(raw).split(",")
    cleaned: list[int] = []
    for v in items:
        n = to_number(v)
        if n is None or not float(n).is_integer() or n <= 0:
            continue
        iv = int(n)
        if iv not in cleaned:
            cleaned.append(iv)
    for did in cleaned:
        if not one_row(db, "SELECT id FROM sys_dept WHERE id = ?", did):
            raise BizError(f"分管部门 {did} 不存在")
    return ",".join(str(x) for x in cleaned) or None


def _role_code(db: Session, role_id) -> str | None:
    row = one_row(db, "SELECT code FROM sys_role WHERE id = ?", role_id)
    return row["code"] if row else None


@router.get("/users")
def list_users(request: Request, user: dict = Depends(require_perm("user:manage")), db: Session = Depends(get_db)):
    q = request.query_params
    keyword = q.get("keyword")
    dept_id = q.get("dept_id")
    role_id = q.get("role_id")
    status = q.get("status")
    _page, size, offset = page_of(request, 30, 100)
    conds: list[str] = []
    params: list = []
    if keyword:
        conds.append("(u.username LIKE ? OR u.real_name LIKE ? OR u.employee_no LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    if dept_id:
        conds.append("u.dept_id = ?")
        params.append(dept_id)
    if role_id:
        conds.append("u.role_id = ?")
        params.append(role_id)
    if status is not None and status != "":
        conds.append("u.status = ?")
        params.append(to_number(status))
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c FROM sys_user u {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT u.id, u.username, u.real_name, u.employee_no, u.email, u.phone, u.status,
           u.last_login_at, u.created_at, u.dept_id, u.role_id, u.managed_dept_ids, d.name AS dept_name,
           r.name AS role_name, r.code AS role_code
           FROM sys_user u LEFT JOIN sys_dept d ON u.dept_id = d.id JOIN sys_role r ON u.role_id = r.id
           {where} ORDER BY u.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)


@router.post("/users")
def create_user(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("user:manage")),
    db: Session = Depends(get_db),
):
    b = payload
    if not b.get("username") or not b.get("real_name") or not b.get("role_id"):
        raise BizError("用户名、姓名、角色为必填项")
    _check_password(b.get("password"))
    if one_row(db, "SELECT id FROM sys_user WHERE username = ?", b.get("username")):
        raise BizError("用户名已存在")
    target_role = _role_code(db, b.get("role_id"))
    if not target_role:
        raise BizError("所选角色不存在")
    if target_role == "sys_admin" and user.get("role_code") != "sys_admin":
        raise BizError("仅系统管理员可以分配系统管理员角色")
    managed = None
    if b.get("managed_dept_ids") not in (None, ""):
        managed = _clean_managed_depts(db, b.get("managed_dept_ids"))
    now = now_str()
    uid = insert(
        db,
        """INSERT INTO sys_user (username, password_hash, real_name, employee_no, email, phone, dept_id, role_id,
           status, managed_dept_ids, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        b.get("username"), hash_password(str(b.get("password"))), b.get("real_name"),
        b.get("employee_no") or None, b.get("email") or None, b.get("phone") or None,
        b.get("dept_id") or None, b.get("role_id"), 0 if parse_int(b.get("status"), 1) == 0 else 1, managed, now, now,
    )
    return ok({"id": uid})


@router.put("/users/{user_id}")
def update_user(
    user_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("user:manage")),
    db: Session = Depends(get_db),
):
    u = one_row(db, "SELECT * FROM sys_user WHERE id = ?", path_id(user_id))
    if not u:
        raise BizError("用户不存在")
    b = payload
    if "role_id" in b and b.get("role_id") is not None:
        target_role = _role_code(db, b.get("role_id"))
        if not target_role:
            raise BizError("所选角色不存在")
        if target_role == "sys_admin" and user.get("role_code") != "sys_admin":
            raise BizError("仅系统管理员可以分配系统管理员角色")
    target_current_role = _role_code(db, u["role_id"])
    if target_current_role == "sys_admin" and user.get("role_code") != "sys_admin":
        raise BizError("仅系统管理员可以修改系统管理员账号")
    status = (0 if parse_int(b.get("status"), 1) == 0 else 1) if "status" in b else u["status"]
    if u["username"] == "admin" and status == 0:
        raise BizError("不能禁用内置管理员")
    managed = u["managed_dept_ids"]
    if "managed_dept_ids" in b:
        managed = _clean_managed_depts(db, b.get("managed_dept_ids"))

    def coalesce(key: str, existing):
        v = b.get(key, existing)
        return existing if v is None else v

    run(
        db,
        """UPDATE sys_user SET real_name = ?, employee_no = ?, email = ?, phone = ?, dept_id = ?, role_id = ?,
           status = ?, managed_dept_ids = ?, updated_at = ? WHERE id = ?""",
        b.get("real_name") or u["real_name"],
        coalesce("employee_no", u["employee_no"]),
        coalesce("email", u["email"]),
        coalesce("phone", u["phone"]),
        coalesce("dept_id", u["dept_id"]),
        coalesce("role_id", u["role_id"]),
        status, managed, now_str(), u["id"],
    )
    # 离职异动：禁用用户且名下仍有资产时，自动创建专项盘点任务
    resigned = None
    if status == 0 and u["status"] == 1:
        try:
            resigned = create_user_inventory(db, user, u, "员工禁用（离职异动）")
        except Exception:  # noqa: BLE001  盘点创建失败不影响禁用
            resigned = None
    return ok({"resigned_inventory": resigned} if resigned else None)


@router.put("/users/{user_id}/reset-password")
def reset_password(
    user_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("user:manage")),
    db: Session = Depends(get_db),
):
    _check_password(payload.get("password"))
    target = one_row(db, "SELECT id, role_id FROM sys_user WHERE id = ?", path_id(user_id))
    if not target:
        raise BizError("用户不存在")
    if _role_code(db, target["role_id"]) == "sys_admin" and user.get("role_code") != "sys_admin":
        raise BizError("仅系统管理员可以重置系统管理员密码")
    run(
        db,
        """UPDATE sys_user SET password_hash = ?, failed_attempts = 0, locked_until = NULL,
           token_epoch = COALESCE(token_epoch, 0) + 1, updated_at = ? WHERE id = ?""",
        hash_password(str(payload.get("password"))), now_str(), target["id"],
    )
    return ok()


@router.delete("/users/{user_id}")
def delete_user(user_id: str, user: dict = Depends(require_perm("user:manage")), db: Session = Depends(get_db)):
    u = one_row(db, "SELECT * FROM sys_user WHERE id = ?", path_id(user_id))
    if not u:
        raise BizError("用户不存在")
    if u["id"] == user["id"]:
        raise BizError("不能删除当前登录账号")
    if u["username"] == "admin":
        raise BizError("不能删除内置管理员")
    if _role_code(db, u["role_id"]) == "sys_admin" and user.get("role_code") != "sys_admin":
        raise BizError("仅系统管理员可以删除系统管理员账号")
    if one_row(db, "SELECT id FROM asset WHERE owner_user_id = ? AND status IN ('in_use','repair','return_pending') LIMIT 1", u["id"]):
        raise BizError("该用户名下仍有在用资产，请先处理归还")
    run(db, "DELETE FROM sys_user WHERE id = ?", u["id"])
    return ok()


# ============ 用户批量导入 ============


@router.get("/users/import-template")
def user_import_template(user: dict = Depends(require_perm("user:manage"))):
    headers = [
        "用户名(必填,唯一)", "姓名(必填)", "工号", "部门(须与系统名称一致)", "角色(企业员工/资产管理员/系统管理员)",
        "邮箱", "手机号", "初始密码(留空则为 123456)",
    ]
    sample = ["wangfang", "王芳", "E0101", "技术部", "企业员工", "wangfang@example.com", "13900000001", ""]
    content = build_xlsx("用户导入", headers, [sample], [18, 14, 12, 22, 30, 22, 14, 26])
    return xlsx_response(content, "user-import-template.xlsx")


@router.post("/users/import")
def import_users(
    file: UploadFile | None = File(default=None),
    user: dict = Depends(require_perm("user:manage")),
    db: Session = Depends(get_db),
):
    if not file:
        raise BizError("请上传 Excel 文件（.xlsx）")
    data = file.file.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise BizError("文件大小超过限制")
    rows = read_xlsx_rows(data, 500)
    role_by_name = {r["name"]: r["id"] for r in all_rows(db, "SELECT id, name FROM sys_role")}
    dept_by_name = {d["name"]: d["id"] for d in all_rows(db, "SELECT id, name FROM sys_dept")}
    errors: list[str] = []
    success = 0
    for idx, row in enumerate(rows):
        row_no = idx + 2
        cell = lambda k: row[k - 1] if k - 1 < len(row) else ""  # noqa: E731
        username = cell(1)
        real_name = cell(2)
        if not username and not real_name:
            continue
        if not username or not real_name:
            errors.append(f"第 {row_no} 行：用户名与姓名必填")
            continue
        if one_row(db, "SELECT id FROM sys_user WHERE username = ?", username):
            errors.append(f"第 {row_no} 行：用户名「{username}」已存在")
            continue
        role_name = cell(5) or "企业员工"
        if role_name not in role_by_name:
            errors.append(f"第 {row_no} 行：角色「{role_name}」不存在（须为：企业员工/资产管理员/系统管理员）")
            continue
        if role_name == "系统管理员" and user.get("role_code") != "sys_admin":
            errors.append(f"第 {row_no} 行：仅系统管理员可以导入系统管理员角色")
            continue
        dept_name = cell(4)
        dept_id = None
        if dept_name:
            dept_id = dept_by_name.get(dept_name)
            if not dept_id:
                errors.append(f"第 {row_no} 行：部门「{dept_name}」在系统中不存在")
                continue
        password = str(cell(8) or "").strip()
        if password:
            if len(password) < 8 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
                errors.append(f"第 {row_no} 行：初始密码须至少 8 位且含字母和数字（留空使用默认 123456）")
                continue
            if len(password.encode("utf-8")) > 72:
                errors.append(f"第 {row_no} 行：初始密码过长（最多 72 字节）")
                continue
        else:
            password = "123456"
        try:
            with db.begin_nested():
                now = now_str()
                insert(
                    db,
                    """INSERT INTO sys_user (username, password_hash, real_name, employee_no, email, phone, dept_id, role_id,
                       status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,1,?,?)""",
                    username, hash_password(password), real_name, cell(3) or None, cell(6) or None, cell(7) or None,
                    dept_id, role_by_name[role_name], now, now,
                )
            success += 1
        except Exception as exc:  # noqa: BLE001
            errors.append(f"第 {row_no} 行：写入失败（{exc}）")
    return ok({"success": success, "errors": errors})


# ============ 数据备份 ============


@router.get("/backup/list")
def backup_list(user: dict = Depends(require_perm("setting:manage"))):
    return ok(list_backups())


@router.get("/backup/download")
def backup_download(user: dict = Depends(require_perm("setting:manage"))):
    """手动备份并下载。"""
    target = create_backup()
    return _file_download(target)


def _file_download(target):
    from fastapi.responses import Response

    return Response(
        content=target.read_bytes(),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{target.name}"',
            "Cache-Control": "no-store",
        },
    )


# ============ 角色与权限 ============


@router.get("/permissions")
def list_permissions(user: dict = Depends(require_perm("role:manage")), db: Session = Depends(get_db)):
    return ok(all_rows(db, "SELECT * FROM sys_permission ORDER BY id"))


@router.get("/roles")
def list_roles(user: dict = Depends(require_perm("role:manage")), db: Session = Depends(get_db)):
    roles = all_rows(db, "SELECT * FROM sys_role ORDER BY id")
    perm_map: dict[int, list[int]] = {}
    for p in all_rows(db, "SELECT role_id, permission_id FROM sys_role_permission"):
        perm_map.setdefault(p["role_id"], []).append(p["permission_id"])
    user_map = {u["role_id"]: u["c"] for u in all_rows(db, "SELECT role_id, COUNT(*) AS c FROM sys_user GROUP BY role_id")}
    for role in roles:
        role["permission_ids"] = perm_map.get(role["id"], [])
        role["user_count"] = user_map.get(role["id"], 0)
    return ok(roles)


def _save_role_perms(db: Session, role_id, ids) -> None:
    valid = {r["id"] for r in all_rows(db, "SELECT id FROM sys_permission")}
    cleaned: list[int] = []
    for pid in ids or []:
        n = to_number(pid)
        if n is not None and float(n).is_integer() and int(n) in valid and int(n) not in cleaned:
            cleaned.append(int(n))
    run(db, "DELETE FROM sys_role_permission WHERE role_id = ?", role_id)
    for pid in cleaned:
        insert(db, "INSERT INTO sys_role_permission (role_id, permission_id) VALUES (?,?)", role_id, pid)


@router.post("/roles")
def create_role(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("role:manage")),
    db: Session = Depends(get_db),
):
    code = payload.get("code")
    name = payload.get("name")
    if not code or not name:
        raise BizError("角色编码和名称必填")
    if not re.match(r"^[a-z_]{2,32}$", str(code)):
        raise BizError("角色编码须为 2-32 位小写字母或下划线")
    if one_row(db, "SELECT id FROM sys_role WHERE code = ?", code):
        raise BizError("角色编码已存在")
    rid = insert(
        db, "INSERT INTO sys_role (code, name, description, created_at) VALUES (?,?,?,?)",
        code, name, payload.get("description") or "", now_str(),
    )
    _save_role_perms(db, rid, payload.get("permission_ids"))
    return ok({"id": rid})


@router.put("/roles/{role_id}")
def update_role(
    role_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("role:manage")),
    db: Session = Depends(get_db),
):
    role = one_row(db, "SELECT * FROM sys_role WHERE id = ?", path_id(role_id))
    if not role:
        raise BizError("角色不存在")
    b = payload
    desc = role["description"] if "description" not in b else (b.get("description") if b.get("description") is not None else role["description"])
    run(db, "UPDATE sys_role SET name = ?, description = ? WHERE id = ?", b.get("name") or role["name"], desc, role["id"])
    if "permission_ids" in b:
        _save_role_perms(db, role["id"], b.get("permission_ids"))
    return ok()


@router.delete("/roles/{role_id}")
def delete_role(role_id: str, user: dict = Depends(require_perm("role:manage")), db: Session = Depends(get_db)):
    role = one_row(db, "SELECT * FROM sys_role WHERE id = ?", path_id(role_id))
    if not role:
        raise BizError("角色不存在")
    if role["is_builtin"]:
        raise BizError("内置角色不可删除")
    if one_row(db, "SELECT id FROM sys_user WHERE role_id = ? LIMIT 1", role["id"]):
        raise BizError("该角色下仍有用户，无法删除")
    run(db, "DELETE FROM sys_role WHERE id = ?", role["id"])
    run(db, "DELETE FROM sys_role_permission WHERE role_id = ?", role["id"])
    return ok()


# ============ 资产分类 ============


@router.get("/categories")
def list_categories(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = all_rows(
        db,
        """SELECT c.*, (SELECT COUNT(*) FROM asset a WHERE a.category_id = c.id) AS asset_count
           FROM asset_category c ORDER BY c.sort, c.id""",
    )
    by_id: dict[int, dict] = {}
    tree: list[dict] = []
    for row in rows:
        row["children"] = []
        by_id[row["id"]] = row
    for row in rows:
        if row["parent_id"] and row["parent_id"] in by_id:
            by_id[row["parent_id"]]["children"].append(row)
        else:
            tree.append(row)
    return ok(tree)


def _check_prefix(db: Session, raw, parent_id, exclude_id=None) -> str | None:
    if not raw:
        return None
    prefix = str(raw).upper()
    if not re.match(r"^[A-Z]{2,6}$", prefix):
        raise BizError("编号前缀须为 2-6 位大写字母")
    if parent_id:
        raise BizError("编号前缀仅根分类可配置")
    if one_row(db, "SELECT id FROM asset_category WHERE no_prefix = ? AND id != ?", prefix, exclude_id if exclude_id is not None else -1):
        raise BizError(f"编号前缀 {prefix} 已被其他分类使用")
    return prefix


@router.post("/categories")
def create_category(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("category:manage")),
    db: Session = Depends(get_db),
):
    b = payload
    name = b.get("name")
    parent_id = b.get("parent_id")
    if not name:
        raise BizError("分类名称不能为空")
    if parent_id:
        p = one_row(db, "SELECT id, parent_id FROM asset_category WHERE id = ?", parent_id)
        if not p:
            raise BizError("上级分类不存在")
        if p["parent_id"]:
            raise BizError("仅支持两级分类")
    prefix = _check_prefix(db, b.get("no_prefix"), parent_id)
    cid = insert(
        db,
        "INSERT INTO asset_category (name, code, parent_id, sort, status, no_prefix, created_at) VALUES (?,?,?,?,?,?,?)",
        name, b.get("code") or None, parent_id or None, b.get("sort") or 0, 0 if b.get("status") == 0 else 1, prefix, now_str(),
    )
    return ok({"id": cid})


@router.put("/categories/{category_id}")
def update_category(
    category_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("category:manage")),
    db: Session = Depends(get_db),
):
    b = payload
    name = b.get("name")
    parent_id = b.get("parent_id")
    if not name:
        raise BizError("分类名称不能为空")
    cid = path_id(category_id)
    if parent_id not in (None, ""):
        pid = to_number(parent_id)
        if pid is None or not float(pid).is_integer():
            raise BizError("上级分类不存在")
        pid = int(pid)
        if pid == cid:
            raise BizError("上级分类不能是自身")
        p = one_row(db, "SELECT id, parent_id FROM asset_category WHERE id = ?", pid)
        if not p:
            raise BizError("上级分类不存在")
        if p["parent_id"]:
            raise BizError("仅支持两级分类")
        if one_row(db, "SELECT id FROM asset_category WHERE parent_id = ? LIMIT 1", cid):
            raise BizError("该分类存在下级分类，不能移动为子分类")
        parent_id = pid
    else:
        parent_id = None
    prefix = _check_prefix(db, b.get("no_prefix"), parent_id, cid)
    run(
        db,
        "UPDATE asset_category SET name = ?, code = ?, parent_id = ?, sort = ?, status = ?, no_prefix = ? WHERE id = ?",
        name, b.get("code") or None, parent_id, b.get("sort") or 0, 0 if b.get("status") == 0 else 1, prefix, cid,
    )
    return ok()


@router.delete("/categories/{category_id}")
def delete_category(category_id: str, user: dict = Depends(require_perm("category:manage")), db: Session = Depends(get_db)):
    cid = path_id(category_id)
    if one_row(db, "SELECT id FROM asset_category WHERE parent_id = ? LIMIT 1", cid):
        raise BizError("存在下级分类，无法删除")
    if one_row(db, "SELECT id FROM asset WHERE category_id = ? LIMIT 1", cid):
        raise BizError("该分类下仍有资产，无法删除")
    run(db, "DELETE FROM asset_category WHERE id = ?", cid)
    return ok()


# ============ 存放区域 ============


@router.get("/areas")
def list_areas(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = all_rows(
        db,
        """SELECT a.*, (SELECT COUNT(*) FROM asset t WHERE t.area_id = a.id AND t.status != 'scrapped') AS asset_count
           FROM storage_area a ORDER BY a.id""",
    )
    return ok(rows)


@router.post("/areas")
def create_area(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("area:manage")),
    db: Session = Depends(get_db),
):
    b = payload
    if not b.get("name"):
        raise BizError("区域名称不能为空")
    if b.get("code") and one_row(db, "SELECT id FROM storage_area WHERE code = ?", b.get("code")):
        raise BizError("区域编码已存在")
    aid = insert(
        db,
        "INSERT INTO storage_area (name, code, type, location, remark, status, created_at) VALUES (?,?,?,?,?,?,?)",
        b.get("name"), b.get("code") or None, b.get("type") or None, b.get("location") or None,
        b.get("remark") or None, 0 if b.get("status") == 0 else 1, now_str(),
    )
    return ok({"id": aid})


@router.put("/areas/{area_id}")
def update_area(
    area_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("area:manage")),
    db: Session = Depends(get_db),
):
    b = payload
    if not b.get("name"):
        raise BizError("区域名称不能为空")
    if b.get("code") and one_row(db, "SELECT id FROM storage_area WHERE code = ? AND id != ?", b.get("code"), path_id(area_id)):
        raise BizError("区域编码已存在")
    run(
        db,
        "UPDATE storage_area SET name = ?, code = ?, type = ?, location = ?, remark = ?, status = ? WHERE id = ?",
        b.get("name"), b.get("code") or None, b.get("type") or None, b.get("location") or None,
        b.get("remark") or None, 0 if b.get("status") == 0 else 1, path_id(area_id),
    )
    return ok()


@router.delete("/areas/{area_id}")
def delete_area(area_id: str, user: dict = Depends(require_perm("area:manage")), db: Session = Depends(get_db)):
    aid = path_id(area_id)
    if one_row(db, "SELECT id FROM asset WHERE area_id = ? AND status != 'scrapped' LIMIT 1", aid):
        raise BizError("该区域下仍有资产，无法删除")
    run(db, "DELETE FROM storage_area WHERE id = ?", aid)
    return ok()


# ============ 通知公告 ============


@router.get("/notices")
def list_notices(request: Request, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    q = request.query_params
    keyword = q.get("keyword")
    status = q.get("status")
    _page, size, offset = page_of(request, 30, 100)
    conds: list[str] = []
    params: list = []
    if keyword:
        conds.append("n.title LIKE ?")
        params.append(f"%{keyword}%")
    if status:
        conds.append("n.status = ?")
        params.append(status)
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c FROM notice n {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT n.*, u.real_name AS publisher_name FROM notice n LEFT JOIN sys_user u ON n.publisher_id = u.id
           {where} ORDER BY n.is_top DESC, n.created_at DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)


@router.post("/notices")
def create_notice(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("notice:manage")),
    db: Session = Depends(get_db),
):
    b = payload
    if not b.get("title") or not b.get("content"):
        raise BizError("标题和内容必填")
    nid = insert(
        db,
        "INSERT INTO notice (title, content, publisher_id, status, is_top, created_at) VALUES (?,?,?,?,?,?)",
        b.get("title"), b.get("content"), user["id"], b.get("status") or "published", 1 if b.get("is_top") else 0, now_str(),
    )
    return ok({"id": nid})


@router.put("/notices/{notice_id}")
def update_notice(
    notice_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("notice:manage")),
    db: Session = Depends(get_db),
):
    n = one_row(db, "SELECT * FROM notice WHERE id = ?", path_id(notice_id))
    if not n:
        raise BizError("公告不存在")
    b = payload
    is_top = n["is_top"] if "is_top" not in b else (1 if b.get("is_top") else 0)
    run(
        db,
        "UPDATE notice SET title = ?, content = ?, status = ?, is_top = ? WHERE id = ?",
        b.get("title") or n["title"], b.get("content") or n["content"], b.get("status") or n["status"], is_top, n["id"],
    )
    return ok()


@router.delete("/notices/{notice_id}")
def delete_notice(notice_id: str, user: dict = Depends(require_perm("notice:manage")), db: Session = Depends(get_db)):
    run(db, "DELETE FROM notice WHERE id = ?", path_id(notice_id))
    return ok()


# ============ 操作日志 ============


def _log_filter(q) -> tuple[str, list]:
    keyword = q.get("keyword")
    module = q.get("module")
    action = q.get("action")
    conds: list[str] = []
    params: list = []
    if keyword:
        conds.append("(username LIKE ? OR path LIKE ? OR detail LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    if module:
        conds.append("module = ?")
        params.append(module)
    if action == "LOGIN":
        conds.append("action = 'LOGIN'")
    elif action == "LOGIN_FAIL":
        conds.append("action = 'LOGIN_FAIL'")
    elif action == "WRITE":
        conds.append("action NOT IN ('LOGIN', 'LOGIN_FAIL')")
    return ("WHERE " + " AND ".join(conds) if conds else ""), params


@router.get("/logs")
def list_logs(request: Request, user: dict = Depends(require_perm("log:view")), db: Session = Depends(get_db)):
    where, params = _log_filter(request.query_params)
    _page, size, offset = page_of(request, 30, 100)
    total = one_row(db, f"SELECT COUNT(*) AS c FROM sys_log {where}", *params)["c"]
    rows = all_rows(db, f"SELECT * FROM sys_log {where} ORDER BY id DESC LIMIT ? OFFSET ?", *params, size, offset)
    return page_resp(rows, total)


@router.get("/logs/export")
def export_logs(request: Request, user: dict = Depends(require_perm("log:view")), db: Session = Depends(get_db)):
    """日志导出（最多 10000 行）。"""
    where, params = _log_filter(request.query_params)
    rows = all_rows(db, f"SELECT * FROM sys_log {where} ORDER BY id DESC LIMIT 10000", *params)
    headers = ["时间", "操作人", "模块", "类型", "接口路径", "请求内容", "IP"]
    data = [[r["created_at"], r["username"], r["module"], r["action"], r["path"], r["detail"], r["ip"]] for r in rows]
    content = build_xlsx("操作日志", headers, data, [20, 12, 12, 12, 34, 50, 16])
    return xlsx_response(content, "operation-logs.xlsx")
