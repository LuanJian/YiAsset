"""采购管理：申请 → 审批 → 到货验收入库（按数量批量生成资产台账）。"""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import now_str, today_str
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, parse_int, path_id, round2, to_number
from app.core.sql import all_rows, insert, one_row, run
from app.services.helpers import (
    add_flow,
    assert_in_scope,
    gen_asset_no,
    gen_purchase_no,
    notify_user,
    scope_dept_cond,
)
from app.services.im import notify_role_with_im

router = APIRouter()


@router.get("")
def list_purchases(request: Request, user: dict = Depends(require_perm("purchase:manage")), db: Session = Depends(get_db)):
    q = request.query_params
    status = q.get("status")
    keyword = q.get("keyword")
    _page, size, offset = page_of(request, 30)
    conds: list[str] = []
    params: list = []
    if status:
        conds.append("o.status = ?")
        params.append(status)
    if keyword:
        conds.append("(o.order_no LIKE ? OR o.asset_name LIKE ? OR o.supplier LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    scope = scope_dept_cond(user, "o.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c FROM purchase_order o {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT o.*, c.name AS category_name, u.real_name AS applicant_name,
           d.name AS dept_name, au.real_name AS approver_name, rv.real_name AS receiver_name, ar.name AS area_name
           FROM purchase_order o
           LEFT JOIN asset_category c ON o.category_id = c.id
           LEFT JOIN sys_user u ON o.applicant_id = u.id
           LEFT JOIN sys_dept d ON o.dept_id = d.id
           LEFT JOIN sys_user au ON o.approver_id = au.id
           LEFT JOIN sys_user rv ON o.receiver_id = rv.id
           LEFT JOIN storage_area ar ON o.area_id = ar.id
           {where} ORDER BY o.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)


@router.post("")
def create_purchase(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("purchase:manage")),
    db: Session = Depends(get_db),
):
    asset_name = payload.get("asset_name")
    category_id = payload.get("category_id")
    reason = payload.get("reason")
    if not asset_name or not category_id or not reason:
        raise BizError("资产名称、分类、采购理由为必填")
    qty = max(1, parse_int(payload.get("quantity"), 1))
    if qty > 200:
        raise BizError("单次采购数量不能超过 200")
    raw_price = payload.get("unit_price")
    price = to_number(raw_price) if raw_price not in (None, "") else None
    if price is not None and (price < 0 or price > 1e9):
        raise BizError("单价必须为 0 到 10 亿之间的数字")
    now = now_str()
    pid = insert(
        db,
        """INSERT INTO purchase_order (order_no, asset_name, category_id, quantity, unit_price, total_amount, supplier,
           reason, expect_date, applicant_id, dept_id, area_id, status, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'pending', ?)""",
        gen_purchase_no(db), asset_name, category_id, qty, price, round2(price * qty) if price else None,
        payload.get("supplier") or None, reason, payload.get("expect_date") or None,
        user["id"], user["dept_id"], payload.get("area_id") or None, now,
    )
    notify_role_with_im(
        db, "sys_admin", "新采购申请待审批",
        f"{user['real_name']} 申请采购「{asset_name}」× {qty}，请审批。", "approval", "purchase", pid,
    )
    return ok({"id": pid})


@router.put("/{purchase_id}/approve")
def approve_purchase(
    purchase_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("purchase:approve")),
    db: Session = Depends(get_db),
):
    o = one_row(db, "SELECT * FROM purchase_order WHERE id = ?", path_id(purchase_id))
    if not o:
        raise BizError("采购单不存在")
    if o["status"] != "pending":
        raise BizError("该采购单不是待审批状态")
    assert_in_scope(db, user, o["dept_id"])
    run(
        db,
        "UPDATE purchase_order SET status = 'approved', approver_id = ?, approve_time = ?, approve_remark = ? WHERE id = ?",
        user["id"], now_str(), payload.get("approve_remark") or "同意", o["id"],
    )
    notify_user(db, o["applicant_id"], "采购申请已通过",
                f"采购申请（{o['order_no']}）已审批通过，到货后请办理验收入库。", "approval", "purchase", o["id"])
    return ok()


@router.put("/{purchase_id}/reject")
def reject_purchase(
    purchase_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("purchase:approve")),
    db: Session = Depends(get_db),
):
    o = one_row(db, "SELECT * FROM purchase_order WHERE id = ?", path_id(purchase_id))
    if not o:
        raise BizError("采购单不存在")
    if o["status"] != "pending":
        raise BizError("该采购单不是待审批状态")
    assert_in_scope(db, user, o["dept_id"])
    remark = payload.get("approve_remark") or "不同意"
    run(
        db,
        "UPDATE purchase_order SET status = 'rejected', approver_id = ?, approve_time = ?, approve_remark = ? WHERE id = ?",
        user["id"], now_str(), remark, o["id"],
    )
    notify_user(db, o["applicant_id"], "采购申请被拒绝", f"采购申请（{o['order_no']}）未通过：{remark}",
                "approval", "purchase", o["id"])
    return ok()


@router.put("/{purchase_id}/cancel")
def cancel_purchase(purchase_id: str, user: dict = Depends(require_perm("purchase:manage")), db: Session = Depends(get_db)):
    """申请人撤回待审批单。"""
    o = one_row(db, "SELECT * FROM purchase_order WHERE id = ?", path_id(purchase_id))
    if not o:
        raise BizError("采购单不存在")
    if o["status"] != "pending":
        raise BizError("仅待审批的采购单可撤回")
    if o["applicant_id"] != user["id"] and user.get("role_code") != "sys_admin":
        raise BizError("只能撤回本人提交的采购申请")
    run(db, "UPDATE purchase_order SET status = 'cancelled' WHERE id = ?", o["id"])
    return ok()


@router.put("/{purchase_id}/receive")
def receive_purchase(
    purchase_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("purchase:manage")),
    db: Session = Depends(get_db),
):
    """到货验收入库：按数量批量生成资产台账。"""
    o = one_row(db, "SELECT * FROM purchase_order WHERE id = ?", path_id(purchase_id))
    if not o:
        raise BizError("采购单不存在")
    if o["status"] != "approved":
        raise BizError("该采购单未通过审批或已入库")
    assert_in_scope(db, user, o["dept_id"])
    raw_qty = payload.get("actual_qty")
    actual_qty = parse_int(raw_qty, 0) if raw_qty not in (None, "") else 0
    if actual_qty <= 0:
        actual_qty = o["quantity"]
    if actual_qty > 200:
        raise BizError("实际入库数量不能超过 200")
    area_id = payload.get("area_id") or o["area_id"]
    if not area_id:
        raise BizError("请选择入库区域")
    if not one_row(db, "SELECT id FROM storage_area WHERE id = ?", area_id):
        raise BizError("入库区域不存在")
    cat = one_row(db, "SELECT id, code FROM asset_category WHERE id = ?", o["category_id"])
    if not cat:
        raise BizError("分类不存在")
    today = today_str()
    now = now_str()
    raw_years = payload.get("depreciation_years")
    dep_years = to_number(raw_years) if raw_years not in (None, "") else None
    raw_rate = payload.get("residual_rate")
    residual_rate = None if raw_rate in (None, "") else to_number(raw_rate)
    created: list[str] = []
    for _ in range(actual_qty):
        no = gen_asset_no(db, cat["code"], cat["id"])
        aid = insert(
            db,
            """INSERT INTO asset (asset_no, name, category_id, brand, model_spec, sn, purchase_date, price, supplier, status,
               area_id, remark, depreciation_years, residual_rate, depreciation_start, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,'in_stock',?,?,?,?,?,?,?)""",
            no, o["asset_name"], o["category_id"], None, None, None, today, o["unit_price"], o["supplier"],
            area_id, f"采购单 {o['order_no']} 验收入库", dep_years, residual_rate, today, now, now,
        )
        add_flow(db, aid, "入库", f"采购验收入库（{o['order_no']}）", user)
        created.append(no)
    run(
        db,
        """UPDATE purchase_order SET status = 'received', receiver_id = ?, receive_time = ?, receive_remark = ?,
           actual_qty = ?, area_id = ? WHERE id = ?""",
        user["id"], now, payload.get("receive_remark") or "", actual_qty, area_id, o["id"],
    )
    notify_user(
        db, o["applicant_id"], "采购已验收入库",
        f"采购单（{o['order_no']}）已验收入库 {actual_qty} 台：{', '.join(created[:3])}{' 等' if len(created) > 3 else ''}。",
        "system", "purchase", o["id"],
    )
    return ok({"asset_nos": created})
