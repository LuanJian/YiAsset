"""归还验收：通过（回库）或拒绝（恢复在用）。"""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import now_str
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, path_id
from app.core.sql import all_rows, one_row, run
from app.services.helpers import add_flow, assert_in_scope, notify_user, scope_dept_cond

router = APIRouter()

LIST_SQL = """FROM return_request o
  JOIN asset a ON o.asset_id = a.id
  LEFT JOIN sys_user ap ON o.applicant_id = ap.id
  LEFT JOIN sys_user ac ON o.acceptor_id = ac.id"""


@router.get("")
def list_returns(request: Request, user: dict = Depends(require_perm("return:accept")), db: Session = Depends(get_db)):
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
        conds.append("(o.return_no LIKE ? OR a.name LIKE ? OR a.asset_no LIKE ? OR ap.real_name LIKE ?)")
        params.extend([f"%{keyword}%"] * 4)
    scope = scope_dept_cond(user, "a.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c {LIST_SQL} {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT o.*, a.name AS asset_name, a.asset_no, ap.real_name AS applicant_name, ac.real_name AS acceptor_name
           {LIST_SQL} {where} ORDER BY o.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)


@router.put("/{return_id}/accept")
def accept(
    return_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("return:accept")),
    db: Session = Depends(get_db),
):
    """验收通过：资产回库。"""
    o = one_row(db, "SELECT * FROM return_request WHERE id = ?", path_id(return_id))
    if not o:
        raise BizError("归还单不存在")
    if o["status"] != "pending":
        raise BizError("该归还申请不是待验收状态")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    if not asset or asset["status"] != "return_pending":
        raise BizError("资产状态已变化，无法验收")
    assert_in_scope(db, user, asset["dept_id"])
    area_id = payload.get("area_id") or (asset or {}).get("area_id")
    now = now_str()
    run(
        db,
        "UPDATE return_request SET status = 'accepted', acceptor_id = ?, accept_time = ?, accept_remark = ? WHERE id = ?",
        user["id"], now, payload.get("accept_remark") or "验收通过", o["id"],
    )
    run(
        db,
        "UPDATE asset SET status = 'in_stock', owner_user_id = NULL, dept_id = NULL, area_id = ?, updated_at = ? WHERE id = ?",
        area_id, now, o["asset_id"],
    )
    if o["borrow_id"]:
        run(db, "UPDATE asset_borrow SET status = 'returned' WHERE id = ?", o["borrow_id"])
    add_flow(db, o["asset_id"], "归还验收入库", f"归还单 {o['return_no']} 验收通过，资产回库", user)
    notify_user(db, o["applicant_id"], "归还验收通过", f"您的归还申请（{o['return_no']}）已验收通过，资产已回库。",
                "approval", "return", o["id"])
    return ok()


@router.put("/{return_id}/reject")
def reject(
    return_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("return:accept")),
    db: Session = Depends(get_db),
):
    """验收拒绝：资产恢复在用。"""
    o = one_row(db, "SELECT * FROM return_request WHERE id = ?", path_id(return_id))
    if not o:
        raise BizError("归还单不存在")
    if o["status"] != "pending":
        raise BizError("该归还申请不是待验收状态")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    if not asset or asset["status"] != "return_pending":
        raise BizError("资产状态已变化，无法验收")
    assert_in_scope(db, user, asset["dept_id"])
    remark = payload.get("accept_remark") or "验收不通过"
    now = now_str()
    run(
        db,
        "UPDATE return_request SET status = 'rejected', acceptor_id = ?, accept_time = ?, accept_remark = ? WHERE id = ?",
        user["id"], now, remark, o["id"],
    )
    run(db, "UPDATE asset SET status = 'in_use', updated_at = ? WHERE id = ?", now, o["asset_id"])
    add_flow(db, o["asset_id"], "归还验收", f"归还申请被拒绝（{remark}），资产恢复在用", user)
    notify_user(db, o["applicant_id"], "归还验收未通过", f"您的归还申请（{o['return_no']}）未通过验收：{remark}",
                "approval", "return", o["id"])
    return ok()
