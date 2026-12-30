"""耗材管理（管理端）：台账、库存告警、出入库登记、记录查询。"""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import days_ago_str, now_str
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, parse_int, path_id, to_number
from app.core.sql import all_rows, insert, one_row, run, scalar
from app.services.im import notify_role_with_im

router = APIRouter()


@router.get("")
def list_consumables(request: Request, user: dict = Depends(require_perm("consumable:manage")), db: Session = Depends(get_db)):
    q = request.query_params
    keyword = q.get("keyword")
    alarm = q.get("alarm")
    _page, size, offset = page_of(request, 30)
    conds: list[str] = []
    params: list = []
    if keyword:
        conds.append("(c.name LIKE ? OR c.ctype LIKE ? OR c.supplier LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    if alarm == "1":
        conds.append("c.stock <= c.warn_stock")
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c FROM consumable c {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT c.*,
           (SELECT COUNT(*) FROM consumable_record cr WHERE cr.consumable_id = c.id AND cr.type = 'out'
              AND cr.created_at >= ?) AS out_30d
           FROM consumable c {where} ORDER BY c.id DESC LIMIT ? OFFSET ?""",
        days_ago_str(30), *params, size, offset,
    )
    return page_resp(rows, total)


@router.get("/stats")
def stats(user: dict = Depends(require_perm("consumable:manage")), db: Session = Depends(get_db)):
    return ok({
        "total_kinds": one_row(db, "SELECT COUNT(*) AS c FROM consumable WHERE status = 1")["c"],
        "alarm_count": one_row(db, "SELECT COUNT(*) AS c FROM consumable WHERE status = 1 AND stock <= warn_stock")["c"],
        "in_30d": one_row(db, "SELECT COALESCE(SUM(quantity), 0) AS c FROM consumable_record WHERE type = 'in' AND created_at >= ?",
                          days_ago_str(30))["c"],
        "out_30d": one_row(db, "SELECT COALESCE(SUM(quantity), 0) AS c FROM consumable_record WHERE type = 'out' AND created_at >= ?",
                           days_ago_str(30))["c"],
    })


def _check_consumable(body: dict) -> tuple[int | None, int | None]:
    if not body.get("name"):
        raise BizError("耗材名称必填")
    stock = None if body.get("stock") is None else parse_int(body.get("stock"), -1)
    if stock is not None and stock < 0:
        raise BizError("库存必须为非负整数")
    warn = None if body.get("warn_stock") is None else parse_int(body.get("warn_stock"), -1)
    if warn is not None and warn < 0:
        raise BizError("告警阈值必须为非负整数")
    raw_price = body.get("price")
    if raw_price not in (None, ""):
        p = to_number(raw_price)
        if p is None or p < 0 or p > 1e9:
            raise BizError("参考单价必须为 0 到 10 亿之间的数字")
    return stock, warn


@router.post("")
def create_consumable(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("consumable:manage")),
    db: Session = Depends(get_db),
):
    stock, warn = _check_consumable(payload)
    now = now_str()
    cid = insert(
        db,
        """INSERT INTO consumable (name, ctype, unit, stock, warn_stock, price, supplier, status, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,1,?,?)""",
        payload.get("name"), payload.get("ctype") or "办公用品", payload.get("unit") or "个",
        stock if stock is not None else 0, warn if warn is not None else 10,
        to_number(payload.get("price")) if payload.get("price") else None, payload.get("supplier") or None, now, now,
    )
    return ok({"id": cid})


@router.put("/{consumable_id}")
def update_consumable(
    consumable_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("consumable:manage")),
    db: Session = Depends(get_db),
):
    c = one_row(db, "SELECT * FROM consumable WHERE id = ?", path_id(consumable_id))
    if not c:
        raise BizError("耗材不存在")
    merged = dict(payload)
    if merged.get("stock") is None:
        merged["stock"] = c["stock"]
    if merged.get("warn_stock") is None:
        merged["warn_stock"] = c["warn_stock"]
    stock, warn = _check_consumable(merged)
    raw_price = payload.get("price")
    price = c["price"] if "price" not in payload else (to_number(raw_price) if raw_price else None)
    run(
        db,
        """UPDATE consumable SET name = ?, ctype = ?, unit = ?, stock = ?, warn_stock = ?, price = ?, supplier = ?,
           status = ?, updated_at = ? WHERE id = ?""",
        payload.get("name") or c["name"],
        payload.get("ctype") if payload.get("ctype") is not None else c["ctype"],
        payload.get("unit") if payload.get("unit") is not None else c["unit"],
        stock, warn, price,
        payload.get("supplier") if payload.get("supplier") is not None else c["supplier"],
        payload.get("status") if payload.get("status") is not None else c["status"],
        now_str(), c["id"],
    )
    return ok()


@router.delete("/{consumable_id}")
def delete_consumable(consumable_id: str, user: dict = Depends(require_perm("consumable:manage")), db: Session = Depends(get_db)):
    c = one_row(db, "SELECT * FROM consumable WHERE id = ?", path_id(consumable_id))
    if not c:
        raise BizError("耗材不存在")
    if one_row(db, "SELECT id FROM consumable_record WHERE consumable_id = ? LIMIT 1", c["id"]):
        raise BizError("该耗材存在出入库记录，无法删除（可停用）")
    run(db, "DELETE FROM consumable WHERE id = ?", c["id"])
    return ok()


@router.post("/{consumable_id}/stock")
def stock_change(
    consumable_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("consumable:manage")),
    db: Session = Depends(get_db),
):
    """入库 / 发放登记。"""
    c = one_row(db, "SELECT * FROM consumable WHERE id = ?", path_id(consumable_id))
    if not c:
        raise BizError("耗材不存在")
    type_ = payload.get("type")
    if type_ not in ("in", "out"):
        raise BizError("类型不合法（in/out）")
    qty = parse_int(payload.get("quantity"), 0)
    if qty <= 0 or qty > 100000:
        raise BizError("数量必须为 1-100000 的整数")
    if type_ == "out" and qty > c["stock"]:
        raise BizError(f"库存不足：当前仅 {c['stock']} {c['unit']}")
    applicant_name = ""
    dept_id = None
    applicant_id = payload.get("applicant_id")
    if type_ == "out":
        applicant = (
            one_row(db, "SELECT * FROM sys_user WHERE id = ? AND status = 1", applicant_id)
            if applicant_id else user
        )
        if not applicant:
            raise BizError("领用人不存在或已禁用")
        applicant_name = applicant["real_name"]
        dept_id = applicant["dept_id"]
    now = now_str()
    insert(
        db,
        """INSERT INTO consumable_record (consumable_id, type, quantity, applicant_id, dept_id, operator_id, remark, created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        c["id"], type_, qty, (applicant_id or user["id"]) if type_ == "out" else None, dept_id,
        user["id"], payload.get("remark") or None, now,
    )
    if type_ == "out":
        res = run(
            db,
            "UPDATE consumable SET stock = stock - ?, updated_at = ? WHERE id = ? AND stock >= ?",
            qty, now, c["id"], qty,
        )
        if (res.rowcount or 0) == 0:
            raise BizError(f"库存不足：当前仅 {c['stock']} {c['unit']}")
    else:
        run(db, "UPDATE consumable SET stock = stock + ?, updated_at = ? WHERE id = ?", qty, now, c["id"])
    new_stock = scalar(db, "SELECT stock FROM consumable WHERE id = ?", c["id"])
    if type_ == "out" and applicant_id and applicant_id != user["id"]:
        notify_role_with_im(
            db, "asset_admin", "耗材发放登记",
            f"{user['real_name']} 已将「{c['name']}」× {qty} {c['unit']} 发放给 {applicant_name}。",
            "system", "consumable", c["id"],
        )
    return ok({"stock": new_stock})


@router.get("/records")
def list_records(request: Request, user: dict = Depends(require_perm("consumable:manage")), db: Session = Depends(get_db)):
    q = request.query_params
    type_ = q.get("type")
    keyword = q.get("keyword")
    _page, size, offset = page_of(request, 30)
    conds: list[str] = []
    params: list = []
    if type_:
        conds.append("cr.type = ?")
        params.append(type_)
    if keyword:
        conds.append("(c.name LIKE ? OR u.real_name LIKE ? OR cr.remark LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(
        db,
        f"""SELECT COUNT(*) AS c FROM consumable_record cr
           JOIN consumable c ON cr.consumable_id = c.id
           LEFT JOIN sys_user u ON cr.applicant_id = u.id {where}""",
        *params,
    )["c"]
    rows = all_rows(
        db,
        f"""SELECT cr.*, c.name AS consumable_name, c.unit, d.name AS dept_name,
           u.real_name AS applicant_name, op.real_name AS operator_name
           FROM consumable_record cr
           JOIN consumable c ON cr.consumable_id = c.id
           LEFT JOIN sys_user u ON cr.applicant_id = u.id
           LEFT JOIN sys_dept d ON cr.dept_id = d.id
           LEFT JOIN sys_user op ON cr.operator_id = op.id
           {where} ORDER BY cr.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)
