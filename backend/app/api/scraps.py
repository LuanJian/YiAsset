"""报废管理：报废申请 → 审批通过（销账）/ 拒绝（恢复原状态）。"""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import now_str
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, path_id, to_number
from app.core.sql import all_rows, insert, one_row, run
from app.services.helpers import add_flow, assert_in_scope, notify_user, scope_dept_cond
from app.services.im import notify_role_with_im

router = APIRouter()

DISPOSAL_TYPES = ("报废", "出售", "捐赠", "置换")


@router.get("")
def list_scraps(request: Request, user: dict = Depends(require_perm("scrap:manage")), db: Session = Depends(get_db)):
    q = request.query_params
    keyword = q.get("keyword")
    approve_status = q.get("approve_status")
    _page, size, offset = page_of(request, 30)
    conds: list[str] = []
    params: list = []
    if approve_status:
        conds.append("s.approve_status = ?")
        params.append(approve_status)
    if keyword:
        conds.append("(a.name LIKE ? OR a.asset_no LIKE ? OR s.reason LIKE ?)")
        params.extend([f"%{keyword}%"] * 3)
    scope = scope_dept_cond(user, "a.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c FROM scrap_record s JOIN asset a ON s.asset_id = a.id {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT s.*, a.name AS asset_name, a.asset_no, a.brand, a.model_spec,
           a.price, a.status AS asset_status, u.real_name AS operator_name, au.real_name AS approver_name
           FROM scrap_record s JOIN asset a ON s.asset_id = a.id
           LEFT JOIN sys_user u ON s.operator_id = u.id
           LEFT JOIN sys_user au ON s.approver_id = au.id
           {where} ORDER BY s.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)


@router.post("")
def create_scrap(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("scrap:manage")),
    db: Session = Depends(get_db),
):
    """报废申请：登记处置方式，资产进入「报废审批中」，等待有 scrap:approve 权限者审批。"""
    asset_id = payload.get("asset_id")
    reason = payload.get("reason")
    disposal_type = payload.get("disposal_type")
    remark = payload.get("remark")
    if not asset_id or not reason:
        raise BizError("请选择资产并填写报废原因")
    if disposal_type and disposal_type not in DISPOSAL_TYPES:
        raise BizError("处置方式不合法")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", asset_id)
    if not asset:
        raise BizError("资产不存在")
    if asset["status"] == "scrapped":
        raise BizError("该资产已是报废状态")
    if asset["status"] == "scrap_pending":
        raise BizError("该资产已有待审批的报废申请")
    if asset["status"] not in ("in_stock", "in_use"):
        raise BizError("资产维修中或待验收，请先处理对应单据")
    assert_in_scope(db, user, asset["dept_id"])
    now = now_str()
    dtype = disposal_type or "报废"
    insert(
        db,
        """INSERT INTO scrap_record (asset_id, reason, remark, operator_id, scrap_date, disposal_type, approve_status,
           from_status, created_at) VALUES (?,?,?,?,?,?, 'pending', ?, ?)""",
        asset["id"], reason, remark or None, user["id"], now, dtype, asset["status"], now,
    )
    run(db, "UPDATE asset SET status = 'scrap_pending', updated_at = ? WHERE id = ?", now, asset["id"])
    add_flow(db, asset["id"], "报废申请", f"提交报废申请（{dtype}）：{reason}，等待审批", user)
    notify_role_with_im(
        db, "sys_admin", "新报废审批待处理",
        f"{user['real_name']} 申请{dtype}资产「{asset['name']}」（{asset['asset_no']}）：{reason}",
        "approval", "scrap", asset["id"],
    )
    return ok()


@router.put("/{scrap_id}/approve")
def approve_scrap(
    scrap_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("scrap:approve")),
    db: Session = Depends(get_db),
):
    """报废审批通过：资产销账为已报废，可登记处置收入。"""
    s = one_row(db, "SELECT * FROM scrap_record WHERE id = ?", path_id(scrap_id))
    if not s:
        raise BizError("报废单不存在")
    if s["approve_status"] != "pending":
        raise BizError("该报废单不是待审批状态")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", s["asset_id"])
    if not asset or asset["status"] != "scrap_pending":
        raise BizError("资产状态已变化，无法审批")
    assert_in_scope(db, user, asset["dept_id"])
    raw_income = payload.get("disposal_income")
    income = (to_number(raw_income) or 0) if raw_income not in (None, "") else None
    if income is not None and (income < 0 or income > 1e9):
        raise BizError("处置收入必须为 0 到 10 亿之间的数字")
    dtype = payload.get("disposal_type") or None
    if dtype and dtype not in DISPOSAL_TYPES:
        raise BizError("处置方式不合法")
    now = now_str()
    final_type = dtype or s["disposal_type"] or "报废"
    run(
        db,
        """UPDATE scrap_record SET approve_status = 'approved', approver_id = ?, approve_time = ?, approve_remark = ?,
           disposal_income = ?, disposal_type = ? WHERE id = ?""",
        user["id"], now, payload.get("approve_remark") or "同意", income, final_type, s["id"],
    )
    run(db, "UPDATE asset SET status = 'scrapped', owner_user_id = NULL, dept_id = NULL, updated_at = ? WHERE id = ?",
        now, asset["id"])
    add_flow(
        db, asset["id"], "报废",
        f"报废审批通过（{final_type}）" + (f"，处置收入 {income:g} 元" if income else ""),
        user,
    )
    if s["operator_id"]:
        notify_user(db, s["operator_id"], "报废申请已通过",
                    f"报废申请已审批通过，资产「{asset['name']}」（{asset['asset_no']}）已销账。",
                    "approval", "scrap", asset["id"])
    return ok()


@router.put("/{scrap_id}/reject")
def reject_scrap(
    scrap_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("scrap:approve")),
    db: Session = Depends(get_db),
):
    """报废审批拒绝：资产恢复原状态。"""
    s = one_row(db, "SELECT * FROM scrap_record WHERE id = ?", path_id(scrap_id))
    if not s:
        raise BizError("报废单不存在")
    if s["approve_status"] != "pending":
        raise BizError("该报废单不是待审批状态")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", s["asset_id"])
    assert_in_scope(db, user, asset["dept_id"] if asset else None)
    remark = payload.get("approve_remark") or "不同意"
    now = now_str()
    run(
        db,
        "UPDATE scrap_record SET approve_status = 'rejected', approver_id = ?, approve_time = ?, approve_remark = ? WHERE id = ?",
        user["id"], now, remark, s["id"],
    )
    if asset and asset["status"] == "scrap_pending":
        run(db, "UPDATE asset SET status = ?, updated_at = ? WHERE id = ?", s["from_status"] or "in_stock", now, asset["id"])
    add_flow(db, s["asset_id"], "报废审批", f"报废申请被拒绝（{remark}）", user)
    if s["operator_id"]:
        notify_user(db, s["operator_id"], "报废申请被拒绝", f"报废申请未通过审批：{remark}",
                    "approval", "scrap", s["asset_id"])
    return ok()
