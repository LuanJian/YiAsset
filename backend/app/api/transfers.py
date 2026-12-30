"""转移调拨：管理员调拨（待签收 / 立即生效）、撤销、员工转移审批。"""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import now_str
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, path_id
from app.core.sql import all_rows, one_row, run
from app.services.helpers import (
    add_flow,
    assert_in_scope,
    gen_transfer_no,
    notify_user,
    scope_dept_cond,
)

router = APIRouter()

LIST_SQL = """FROM asset_transfer o
  JOIN asset a ON o.asset_id = a.id
  LEFT JOIN sys_user ap ON o.applicant_id = ap.id
  LEFT JOIN sys_user fu ON o.from_user_id = fu.id
  LEFT JOIN sys_user tu ON o.to_user_id = tu.id
  LEFT JOIN storage_area fa ON o.from_area_id = fa.id
  LEFT JOIN storage_area ta ON o.to_area_id = ta.id"""


@router.get("")
def list_transfers(request: Request, user: dict = Depends(require_perm("transfer:manage")), db: Session = Depends(get_db)):
    q = request.query_params
    status = q.get("status")
    type_ = q.get("type")
    keyword = q.get("keyword")
    _page, size, offset = page_of(request, 30)
    conds: list[str] = []
    params: list = []
    if type_:
        conds.append("o.type = ?")
        params.append(type_)
    if status:
        conds.append("o.status = ?")
        params.append(status)
    if keyword:
        conds.append("(o.transfer_no LIKE ? OR a.name LIKE ? OR a.asset_no LIKE ? OR ap.real_name LIKE ?)")
        params.extend([f"%{keyword}%"] * 4)
    scope = scope_dept_cond(user, "a.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c {LIST_SQL} {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT o.*, a.name AS asset_name, a.asset_no, a.status AS asset_status,
           ap.real_name AS applicant_name, fu.real_name AS from_user_name, tu.real_name AS to_user_name,
           fa.name AS from_area_name, ta.name AS to_area_name
           {LIST_SQL} {where} ORDER BY o.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)


@router.post("")
def create_allocate(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("transfer:manage")),
    db: Session = Depends(get_db),
):
    """管理员发起调拨：立即生效；指定了新使用人时进入待签收。"""
    asset_id = payload.get("asset_id")
    to_user_id = payload.get("to_user_id")
    to_area_id = payload.get("to_area_id")
    to_dept_id = payload.get("to_dept_id")
    reason = payload.get("reason")
    if not asset_id:
        raise BizError("请选择资产")
    if not to_area_id and not to_user_id and not to_dept_id:
        raise BizError("请至少指定新的区域、使用人或部门")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", asset_id)
    if not asset:
        raise BizError("资产不存在")
    if asset["status"] not in ("in_stock", "in_use"):
        raise BizError("该资产当前状态不允许调拨")
    assert_in_scope(db, user, asset["dept_id"])
    target_user = None
    if to_user_id:
        target_user = one_row(db, "SELECT * FROM sys_user WHERE id = ? AND status = 1", to_user_id)
        if not target_user:
            raise BizError("新使用人不存在或已禁用")
        if target_user["id"] == asset["owner_user_id"] and not to_area_id and not to_dept_id:
            raise BizError("未产生任何变更")
    new_dept = to_dept_id or (target_user["dept_id"] if target_user else asset["dept_id"])
    new_area = to_area_id or asset["area_id"]
    if to_dept_id and not one_row(db, "SELECT id FROM sys_dept WHERE id = ?", to_dept_id):
        raise BizError("目标部门不存在")
    if to_area_id and not one_row(db, "SELECT id FROM storage_area WHERE id = ?", to_area_id):
        raise BizError("目标存放区域不存在")
    need_confirm = bool(to_user_id)
    now = now_str()
    area_row = one_row(db, "SELECT name FROM storage_area WHERE id = ?", new_area) if new_area else None
    area_name = "原区域" if new_area == asset["area_id"] else ((area_row or {}).get("name") or new_area)
    new_status = "in_use" if target_user else ("in_use" if asset["status"] == "in_use" else "in_stock")
    run(
        db,
        """INSERT INTO asset_transfer (transfer_no, asset_id, type, applicant_id, from_user_id, to_user_id,
           from_area_id, to_area_id, reason, status, approver_id, approve_time, completed_time, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        gen_transfer_no(db), asset["id"], "allocate", user["id"], asset["owner_user_id"], to_user_id or None,
        asset["area_id"], new_area, reason or "管理员调拨",
        "pending_confirm" if need_confirm else "completed", user["id"], now, None if need_confirm else now, now,
    )
    run(
        db,
        "UPDATE asset SET owner_user_id = ?, dept_id = ?, area_id = ?, status = ?, updated_at = ? WHERE id = ?",
        to_user_id or None, new_dept, new_area, new_status, now, asset["id"],
    )
    detail = "管理员调拨："
    if target_user:
        detail += f"使用人变更为 {target_user['real_name']}（{'待签收' if need_confirm else '已生效'}）；"
    detail += f"存放区域变更为 {area_name}"
    add_flow(db, asset["id"], "调拨", detail, user)
    if to_user_id:
        notify_user(
            db, to_user_id, "资产调拨待您签收",
            f"资产「{asset['name']}」（{asset['asset_no']}）已调拨给您，请核对实物后在\"我的资产\"中签收。",
            "system", "transfer", asset["id"],
        )
    return ok()


@router.put("/{transfer_id}/cancel")
def cancel_allocate(
    transfer_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("transfer:manage")),
    db: Session = Depends(get_db),
):
    """管理员撤销未签收的调拨：资产恢复原使用人与位置。"""
    o = one_row(db, "SELECT * FROM asset_transfer WHERE id = ?", path_id(transfer_id))
    if not o:
        raise BizError("调拨单不存在")
    if o["status"] != "pending_confirm":
        raise BizError("仅待签收的调拨可撤销")
    asset_row = one_row(db, "SELECT dept_id FROM asset WHERE id = ?", o["asset_id"])
    assert_in_scope(db, user, asset_row["dept_id"] if asset_row else None)
    now = now_str()
    run(db, "UPDATE asset_transfer SET status = 'cancelled', approve_remark = ? WHERE id = ?",
        payload.get("cancel_remark") or "接收前撤销", o["id"])
    from_user = one_row(db, "SELECT dept_id FROM sys_user WHERE id = ?", o["from_user_id"]) if o["from_user_id"] else None
    run(
        db,
        "UPDATE asset SET owner_user_id = ?, dept_id = ?, area_id = ?, status = ?, updated_at = ? WHERE id = ?",
        o["from_user_id"] or None,
        (from_user or {}).get("dept_id") if o["from_user_id"] else None,
        o["from_area_id"],
        "in_use" if o["from_user_id"] else "in_stock",
        now, o["asset_id"],
    )
    add_flow(db, o["asset_id"], "调拨撤销", f"调拨单 {o['transfer_no']} 被撤销，资产恢复原使用人与位置", user)
    if o["to_user_id"]:
        notify_user(db, o["to_user_id"], "调拨已撤销", f"调拨单（{o['transfer_no']}）已被管理员撤销，资产无需签收。",
                    "system", "transfer", o["id"])
    return ok()


@router.put("/{transfer_id}/approve")
def approve_transfer(
    transfer_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("transfer:manage")),
    db: Session = Depends(get_db),
):
    """审批员工转移申请：通过后立即生效（指定了新使用人时进入待签收）。"""
    o = one_row(db, "SELECT * FROM asset_transfer WHERE id = ?", path_id(transfer_id))
    if not o:
        raise BizError("单据不存在")
    if o["type"] != "transfer":
        raise BizError("该单据不是员工转移申请")
    if o["status"] != "pending":
        raise BizError("该申请不是待审批状态")
    if o["current_stage"] == "dept":
        raise BizError("该申请正在等待部门负责人审批")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    assert_in_scope(db, user, asset["dept_id"] if asset else None)
    if not asset:
        raise BizError("资产不存在")
    # 审批时校验资产仍归申请人且在用，防止中途归还/调拨后误审批
    if asset["owner_user_id"] != o["applicant_id"] or asset["status"] != "in_use":
        raise BizError("该资产当前状态已变化（可能已归还或调拨），无法审批，请拒绝该申请")
    target_name = ""
    need_confirm = bool(o["to_user_id"])
    now = now_str()
    run(
        db,
        """UPDATE asset_transfer SET status = ?, approver_id = ?, approve_time = ?, approve_remark = ?, completed_time = ?
           WHERE id = ?""",
        "pending_confirm" if need_confirm else "completed", user["id"], now,
        payload.get("approve_remark") or "同意", None if need_confirm else now, o["id"],
    )
    if o["to_user_id"]:
        tu = one_row(db, "SELECT * FROM sys_user WHERE id = ?", o["to_user_id"])
        if tu:
            run(db, "UPDATE asset SET owner_user_id = ?, dept_id = ?, updated_at = ? WHERE id = ?",
                tu["id"], tu["dept_id"], now, asset["id"])
            target_name = f"使用人变更为 {tu['real_name']}"
    if o["to_area_id"]:
        run(db, "UPDATE asset SET area_id = ?, updated_at = ? WHERE id = ?", o["to_area_id"], now, asset["id"])
        ar = one_row(db, "SELECT name FROM storage_area WHERE id = ?", o["to_area_id"])
        target_name += ("；" if target_name else "") + f"存放区域调整为 {(ar or {}).get('name') or o['to_area_id']}"
    add_flow(db, asset["id"], "转移", f"转移申请审批通过：{target_name or '无变更'}", user)
    notify_user(db, o["applicant_id"], "转移申请已通过", f"您的转移申请（{o['transfer_no']}）已审批通过。",
                "approval", "transfer", o["id"])
    if o["to_user_id"]:
        notify_user(
            db, o["to_user_id"], "资产转移待您签收",
            f"资产「{asset['name']}」（{asset['asset_no']}）已转移给您，请核对实物后在\"我的资产\"中签收。",
            "system", "transfer", o["id"],
        )
    return ok()


@router.put("/{transfer_id}/reject")
def reject_transfer(
    transfer_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("transfer:manage")),
    db: Session = Depends(get_db),
):
    o = one_row(db, "SELECT * FROM asset_transfer WHERE id = ?", path_id(transfer_id))
    if not o:
        raise BizError("单据不存在")
    if o["type"] != "transfer":
        raise BizError("该单据不是员工转移申请")
    if o["status"] != "pending":
        raise BizError("该申请不是待审批状态")
    if o["current_stage"] == "dept":
        raise BizError("该申请正在等待部门负责人审批")
    asset_row = one_row(db, "SELECT dept_id FROM asset WHERE id = ?", o["asset_id"])
    assert_in_scope(db, user, asset_row["dept_id"] if asset_row else None)
    remark = payload.get("approve_remark") or "不同意"
    run(
        db,
        "UPDATE asset_transfer SET status = 'rejected', approver_id = ?, approve_time = ?, approve_remark = ? WHERE id = ?",
        user["id"], now_str(), remark, o["id"],
    )
    add_flow(db, o["asset_id"], "转移审批", f"转移申请被拒绝（{remark}）", user)
    notify_user(db, o["applicant_id"], "转移申请被拒绝", f"您的转移申请（{o['transfer_no']}）未通过：{remark}",
                "approval", "transfer", o["id"])
    return ok()
