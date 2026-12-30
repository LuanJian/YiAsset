"""领用管理：审批、拒绝、发放。"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import diff_days, now_str, parse_date, today_str
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, path_id
from app.core.sql import all_rows, one_row, run
from app.services.helpers import add_flow, assert_in_scope, notify_user, scope_dept_cond

router = APIRouter()

LIST_SQL = """FROM asset_borrow o
  JOIN asset a ON o.asset_id = a.id
  LEFT JOIN sys_user ap ON o.applicant_id = ap.id
  LEFT JOIN sys_dept d ON o.dept_id = d.id
  LEFT JOIN sys_user au ON o.approver_id = au.id
  LEFT JOIN sys_user is2 ON o.issuer_id = is2.id
  LEFT JOIN sys_user du ON o.dept_approver_id = du.id"""


def _with_overdue_days(rows: list[dict]) -> list[dict]:
    today = today_str()
    today_date = date.today()
    for r in rows:
        r["overdue_days"] = None
        if r["status"] == "issued" and r["expect_return_date"] and r["expect_return_date"] < today:
            exp = parse_date(r["expect_return_date"])
            if exp:
                r["overdue_days"] = diff_days(today_date, exp)
    return rows


@router.get("")
def list_borrows(request: Request, user: dict = Depends(require_perm("borrow:approve")), db: Session = Depends(get_db)):
    q = request.query_params
    status = q.get("status")
    keyword = q.get("keyword")
    stage = q.get("stage")
    _page, size, offset = page_of(request, 30)
    conds: list[str] = []
    params: list = []
    if status:
        conds.append("o.status = ?")
        params.append(status)
    if stage:
        conds.append("o.current_stage = ?")
        params.append(stage)
    if keyword:
        conds.append("(o.apply_no LIKE ? OR a.name LIKE ? OR a.asset_no LIKE ? OR ap.real_name LIKE ?)")
        params.extend([f"%{keyword}%"] * 4)
    scope = scope_dept_cond(user, "o.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c {LIST_SQL} {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT o.*, a.name AS asset_name, a.asset_no, ap.real_name AS applicant_name,
           d.name AS dept_name, au.real_name AS approver_name, is2.real_name AS issuer_name, du.real_name AS dept_approver_name
           {LIST_SQL} {where} ORDER BY o.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(_with_overdue_days(rows), total)


@router.put("/{borrow_id}/approve")
def approve(
    borrow_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("borrow:approve")),
    db: Session = Depends(get_db),
):
    """审批通过：多级模式下仅处理部门级已批（current_stage=admin）的单据。"""
    o = one_row(db, "SELECT * FROM asset_borrow WHERE id = ?", path_id(borrow_id))
    if not o:
        raise BizError("申请单不存在")
    if o["status"] != "pending":
        raise BizError("该申请不是待审批状态")
    if o["current_stage"] == "dept":
        raise BizError("该申请正在等待部门负责人审批")
    assert_in_scope(db, user, o["dept_id"])
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    if not asset or asset["status"] != "in_stock":
        raise BizError("该资产已不在库，无法审批")
    remark = payload.get("approve_remark") or "同意"
    run(
        db,
        "UPDATE asset_borrow SET status = 'approved', approver_id = ?, approve_time = ?, approve_remark = ? WHERE id = ?",
        user["id"], now_str(), remark, o["id"],
    )
    add_flow(db, o["asset_id"], "领用审批", f"审批通过（{remark}）", user)
    notify_user(
        db, o["applicant_id"], "领用申请已通过",
        f"您的领用申请（{o['apply_no']}）已审批通过，等待资产管理员发放。", "approval", "borrow", o["id"],
    )
    return ok()


@router.put("/{borrow_id}/reject")
def reject(
    borrow_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("borrow:approve")),
    db: Session = Depends(get_db),
):
    o = one_row(db, "SELECT * FROM asset_borrow WHERE id = ?", path_id(borrow_id))
    if not o:
        raise BizError("申请单不存在")
    if o["status"] != "pending":
        raise BizError("该申请不是待审批状态")
    if o["current_stage"] == "dept":
        raise BizError("该申请正在等待部门负责人审批")
    assert_in_scope(db, user, o["dept_id"])
    remark = payload.get("approve_remark") or "不同意"
    run(
        db,
        "UPDATE asset_borrow SET status = 'rejected', approver_id = ?, approve_time = ?, approve_remark = ? WHERE id = ?",
        user["id"], now_str(), remark, o["id"],
    )
    add_flow(db, o["asset_id"], "领用审批", f"审批拒绝（{remark}）", user)
    notify_user(
        db, o["applicant_id"], "领用申请被拒绝",
        f"您的领用申请（{o['apply_no']}）未通过审批：{remark}", "approval", "borrow", o["id"],
    )
    return ok()


@router.put("/{borrow_id}/issue")
def issue(
    borrow_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("borrow:issue")),
    db: Session = Depends(get_db),
):
    """发放：待发放 → 已发放，资产转入用。"""
    o = one_row(db, "SELECT * FROM asset_borrow WHERE id = ?", path_id(borrow_id))
    if not o:
        raise BizError("申请单不存在")
    if o["status"] != "approved":
        raise BizError("该申请不是待发放状态")
    assert_in_scope(db, user, o["dept_id"])
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    if not asset or asset["status"] != "in_stock":
        raise BizError("该资产已不在库，无法发放")
    applicant = one_row(db, "SELECT * FROM sys_user WHERE id = ?", o["applicant_id"])
    if not applicant or not applicant["status"]:
        raise BizError("申请人已不存在或被禁用")
    now = now_str()
    run(db, "UPDATE asset_borrow SET status = 'issued', issuer_id = ?, issue_time = ? WHERE id = ?", user["id"], now, o["id"])
    run(
        db,
        """UPDATE asset SET status = 'in_use', owner_user_id = ?, dept_id = ?, area_id = ?, updated_at = ? WHERE id = ?""",
        o["applicant_id"], applicant["dept_id"], payload.get("area_id") or asset["area_id"], now, asset["id"],
    )
    add_flow(db, asset["id"], "领用发放", f"发放给 {applicant['real_name']}（{o['apply_no']}）", user)
    notify_user(
        db, o["applicant_id"], "资产已发放",
        f"您申请的资产「{asset['name']}」（{asset['asset_no']}）已发放，请在\"我的资产\"中查看。",
        "approval", "borrow", o["id"],
    )
    return ok()
