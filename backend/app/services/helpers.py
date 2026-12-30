"""公共业务辅助：单号生成、流转记录、站内消息、部门数据权限。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.clock import now_str, today_str
from app.core.respond import BizError, parse_int
from app.core.sql import all_rows, insert, one_row


def _gen_no(db: Session, table: str, col: str, prefix: str) -> str:
    full = prefix + today_str().replace("-", "")
    row = one_row(db, f"SELECT MAX({col}) AS m FROM {table} WHERE {col} LIKE ?", full + "%")
    m = row["m"] if row else None
    seq = parse_int(str(m)[len(full):], 0) + 1 if m else 1
    return full + str(seq).zfill(3)


def gen_borrow_no(db: Session) -> str:
    return _gen_no(db, "asset_borrow", "apply_no", "LY")


def gen_transfer_no(db: Session) -> str:
    return _gen_no(db, "asset_transfer", "transfer_no", "ZY")


def gen_repair_no(db: Session) -> str:
    return _gen_no(db, "repair_order", "order_no", "WX")


def gen_return_no(db: Session) -> str:
    return _gen_no(db, "return_request", "return_no", "GH")


def gen_purchase_no(db: Session) -> str:
    return _gen_no(db, "purchase_order", "order_no", "CG")


def gen_task_no(db: Session) -> str:
    return _gen_no(db, "inventory_task", "task_no", "PD")


def gen_asset_no(db: Session, category_code: str | None, category_id) -> str:
    """资产编号：分类前缀（大写字母）+ '-' + 4 位流水，如 PC-0042。

    前缀取分类自身，未配置回溯根分类，再退 OTH。
    """
    prefix = None
    if category_id:
        c = one_row(db, "SELECT no_prefix, parent_id FROM asset_category WHERE id = ?", category_id)
        if c and c.get("no_prefix"):
            prefix = c["no_prefix"]
        elif c and c.get("parent_id"):
            p = one_row(db, "SELECT no_prefix FROM asset_category WHERE id = ?", c["parent_id"])
            prefix = (p or {}).get("no_prefix") or None
    if not prefix:
        prefix = "OTH"
    row = one_row(db, "SELECT MAX(asset_no) AS m FROM asset WHERE asset_no LIKE ?", prefix + "-%")
    m = row["m"] if row else None
    seq = 1
    if m and str(m)[len(prefix) + 1:].isdigit():
        seq = int(str(m)[len(prefix) + 1:]) + 1
    while True:
        no = f"{prefix}-{str(seq).zfill(4)}"
        seq += 1
        if not one_row(db, "SELECT id FROM asset WHERE asset_no = ?", no):
            return no


def add_flow(db: Session, asset_id, action: str, detail: str | None = None, operator: dict | None = None) -> None:
    insert(
        db,
        "INSERT INTO asset_flow (asset_id, action, detail, operator_id, operator_name, created_at) VALUES (?,?,?,?,?,?)",
        asset_id,
        action,
        detail or "",
        (operator or {}).get("id"),
        (operator or {}).get("real_name") or "系统",
        now_str(),
    )


def notify_user(
    db: Session,
    user_id,
    title: str,
    content: str | None,
    type_: str = "system",
    ref_type: str | None = None,
    ref_id=None,
) -> None:
    insert(
        db,
        "INSERT INTO message (user_id, title, content, type, ref_type, ref_id, is_read, created_at) VALUES (?,?,?,?,?,?,0,?)",
        user_id,
        title,
        content or "",
        type_,
        ref_type,
        ref_id,
        now_str(),
    )


def notify_role(
    db: Session,
    role_code: str,
    title: str,
    content: str | None,
    type_: str = "system",
    ref_type: str | None = None,
    ref_id=None,
) -> None:
    users = all_rows(
        db,
        """SELECT u.id FROM sys_user u JOIN sys_role r ON u.role_id = r.id
           WHERE r.code = ? AND u.status = 1""",
        role_code,
    )
    for u in users:
        notify_user(db, u["id"], title, content, type_, ref_type, ref_id)


def scope_dept_cond(user: dict, col: str) -> tuple[str, list[int]] | None:
    """部门数据权限：分管管理员的部门过滤条件；None 表示不受限。"""
    if user.get("role_code") == "sys_admin" or not user.get("managed_depts"):
        return None
    depts = user["managed_depts"]
    placeholders = ",".join("?" * len(depts))
    return f"{col} IN ({placeholders})", list(depts)


def assert_in_scope(db: Session, user: dict, dept_id) -> None:
    """写操作前的部门归属校验；未分配部门的对象同样视为不在分管内。"""
    if user.get("role_code") == "sys_admin":
        return
    managed = user.get("managed_depts")
    if managed:
        if dept_id is None:
            raise BizError("该对象未分配部门，不在您的分管范围内")
        if int(dept_id) not in [int(x) for x in managed]:
            row = one_row(db, "SELECT name FROM sys_dept WHERE id = ?", dept_id)
            name = (row or {}).get("name") or str(dept_id)
            raise BizError(f"该单据归属部门「{name}」不在您的分管范围内")
