"""维修工单：受理、完成、转报废、重试同步 YiDesk。"""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import now_str
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, path_id, to_number
from app.core.sql import all_rows, insert, one_row, run
from app.services.helpers import add_flow, assert_in_scope, notify_user, scope_dept_cond
from app.services.yidesk import retry_repair_sync

router = APIRouter()

LIST_SQL = """FROM repair_order o
  JOIN asset a ON o.asset_id = a.id
  LEFT JOIN sys_user rp ON o.reporter_id = rp.id
  LEFT JOIN sys_user hd ON o.handler_id = hd.id"""


@router.get("")
def list_repairs(request: Request, user: dict = Depends(require_perm("repair:manage")), db: Session = Depends(get_db)):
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
        conds.append("(o.order_no LIKE ? OR a.name LIKE ? OR a.asset_no LIKE ? OR rp.real_name LIKE ?)")
        params.extend([f"%{keyword}%"] * 4)
    scope = scope_dept_cond(user, "a.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c {LIST_SQL} {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT o.*, a.name AS asset_name, a.asset_no, rp.real_name AS reporter_name, hd.real_name AS handler_name
           {LIST_SQL} {where} ORDER BY o.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)


@router.put("/{repair_id}/accept")
def accept(repair_id: str, user: dict = Depends(require_perm("repair:manage")), db: Session = Depends(get_db)):
    """受理：待受理 → 维修中，资产转为维修中。"""
    o = one_row(db, "SELECT * FROM repair_order WHERE id = ?", path_id(repair_id))
    if not o:
        raise BizError("工单不存在")
    if o["status"] != "pending":
        raise BizError("该工单不是待受理状态")
    asset = one_row(db, "SELECT dept_id FROM asset WHERE id = ?", o["asset_id"])
    assert_in_scope(db, user, asset["dept_id"] if asset else None)
    now = now_str()
    run(db, "UPDATE repair_order SET status = 'repairing', handler_id = ?, accept_time = ? WHERE id = ?",
        user["id"], now, o["id"])
    run(db, "UPDATE asset SET status = 'repair', updated_at = ? WHERE id = ?", now, o["asset_id"])
    add_flow(db, o["asset_id"], "送修受理", f"维修工单 {o['order_no']} 已受理，进入维修", user)
    notify_user(db, o["reporter_id"], "维修工单已受理", f"您报修的资产（工单 {o['order_no']}）已受理，正在维修中。",
                "repair", "repair", o["id"])
    return ok()


@router.put("/{repair_id}/finish")
def finish(
    repair_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("repair:manage")),
    db: Session = Depends(get_db),
):
    """维修完成：恢复在用；可选登记费用。"""
    o = one_row(db, "SELECT * FROM repair_order WHERE id = ?", path_id(repair_id))
    if not o:
        raise BizError("工单不存在")
    if o["status"] != "repairing":
        raise BizError("该工单不是维修中状态")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    if not asset:
        raise BizError("资产不存在")
    assert_in_scope(db, user, asset["dept_id"])
    raw_cost = payload.get("cost")
    if raw_cost not in (None, ""):
        parsed_cost = to_number(raw_cost)
        if parsed_cost is None or parsed_cost < 0 or parsed_cost > 1e9:
            raise BizError("维修费用必须为 0 到 10 亿之间的数字")
        cost = parsed_cost
    else:
        cost = o["cost"] or 0
    now = now_str()
    remark = payload.get("handle_remark") or ""
    run(db, "UPDATE repair_order SET status = 'completed', cost = ?, handle_remark = ?, finish_time = ? WHERE id = ?",
        cost, remark, now, o["id"])
    run(db, "UPDATE asset SET status = 'in_use', updated_at = ? WHERE id = ?", now, asset["id"])
    detail = f"工单 {o['order_no']} 维修完成" + (f"，费用 {cost:g} 元" if cost else "") + (f"：{remark}" if remark else "")
    add_flow(db, asset["id"], "维修完成", detail, user)
    if asset and asset.get("owner_user_id"):
        notify_user(db, asset["owner_user_id"], "维修完成",
                    f"您名下资产「{asset['name']}」（{asset['asset_no']}）维修完成，已恢复使用。", "repair", "repair", o["id"])
    return ok()


@router.put("/{repair_id}/scrap")
def scrap(
    repair_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("repair:manage")),
    db: Session = Depends(get_db),
):
    """维修转报废。"""
    o = one_row(db, "SELECT * FROM repair_order WHERE id = ?", path_id(repair_id))
    if not o:
        raise BizError("工单不存在")
    if o["status"] != "repairing":
        raise BizError("该工单不是维修中状态")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    if not asset:
        raise BizError("资产不存在")
    assert_in_scope(db, user, asset["dept_id"])
    reason = payload.get("reason") or f"维修无法修复（工单 {o['order_no']}）"
    now = now_str()
    run(db, "UPDATE repair_order SET status = 'scrapped', handle_remark = ?, finish_time = ? WHERE id = ?", reason, now, o["id"])
    run(db, "UPDATE asset SET status = 'scrapped', owner_user_id = NULL, dept_id = NULL, updated_at = ? WHERE id = ?", now, asset["id"])
    insert(
        db,
        "INSERT INTO scrap_record (asset_id, reason, remark, operator_id, scrap_date, created_at) VALUES (?,?,?,?,?,?)",
        asset["id"], reason, f"由维修工单 {o['order_no']} 转报废", user["id"], now, now,
    )
    add_flow(db, asset["id"], "转报废", reason, user)
    if asset.get("owner_user_id"):
        notify_user(db, asset["owner_user_id"], "资产报废通知",
                    f"您名下资产「{asset['name']}」（{asset['asset_no']}）经维修确认无法修复，已作报废处理。",
                    "system", "asset", asset["id"])
    return ok()


@router.put("/{repair_id}/retry-sync")
def retry_sync(repair_id: str, user: dict = Depends(require_perm("repair:manage")), db: Session = Depends(get_db)):
    """手动重试同步 YiDesk（仅失败单）。"""
    o = one_row(db, "SELECT * FROM repair_order WHERE id = ?", path_id(repair_id))
    if not o:
        raise BizError("工单不存在")
    if o["sync_status"] != "failed":
        raise BizError("仅同步失败的工单可重试")
    asset_row = one_row(db, "SELECT dept_id FROM asset WHERE id = ?", o["asset_id"])
    assert_in_scope(db, user, asset_row["dept_id"] if asset_row else None)
    retry_repair_sync(db, o["id"])
    return ok()
