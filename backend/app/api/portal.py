"""员工端：公告、资产查询、领用/转移/维修/归还申请、我的资产、部门审批、耗材领用。"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import diff_days, now_str, parse_date, today_str
from app.core.deps import get_current_user, get_db
from app.core.respond import BizError, ok, page_of, page_resp, parse_int, path_id
from app.core.sql import all_rows, insert, one_row, run, scalar
from app.services.helpers import (
    add_flow,
    gen_borrow_no,
    gen_repair_no,
    gen_return_no,
    gen_transfer_no,
    notify_user,
)
from app.services.im import notify_role_with_im, push_im_async
from app.services.settings import get_settings
from app.services.yidesk import enqueue_outbox, map_category

router = APIRouter()


def _resolve_approval_stage(db: Session, user: dict) -> tuple[str, int | None]:
    """多级审批：判定申请人所属部门负责人；返回 (stage, dept_leader_id)。"""
    if get_settings(db).get("approval_multi_level") != "on":
        return "admin", None
    leader_id = None
    if user.get("dept_id"):
        row = one_row(db, "SELECT leader_user_id FROM sys_dept WHERE id = ?", user["dept_id"])
        leader_id = (row or {}).get("leader_user_id")
    if leader_id and leader_id != user["id"]:
        return "dept", leader_id
    return "admin", None


def _notify_dept_leader(db: Session, leader_id, title: str, content: str) -> None:
    """部门级待审通知（给具体负责人：站内 + IM 群）。"""
    notify_user(db, leader_id, title, content, "approval")
    push_im_async(title, content)


def _require_my_asset(db: Session, user: dict, asset_id, expected_status: str) -> dict:
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", asset_id)
    if not asset:
        raise BizError("资产不存在")
    if asset["owner_user_id"] != user["id"]:
        raise BizError("只能操作本人名下的资产")
    if asset["status"] != expected_status:
        raise BizError("资产当前状态不允许该操作")
    pending = one_row(
        db,
        "SELECT id FROM asset_transfer WHERE asset_id = ? AND to_user_id = ? AND status = 'pending_confirm' LIMIT 1",
        asset_id, user["id"],
    )
    if pending:
        raise BizError("该资产尚有待签收的调拨，请先在\"我的资产\"中签收")
    return asset


# ============ 通知公告 ============


@router.get("/notices")
def notices(request: Request, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    _page, size, offset = page_of(request, 30)
    total = one_row(db, "SELECT COUNT(*) AS c FROM notice WHERE status = 'published'")["c"]
    rows = all_rows(
        db,
        """SELECT n.id, n.title, n.content, n.is_top, n.created_at, u.real_name AS publisher_name
           FROM notice n LEFT JOIN sys_user u ON n.publisher_id = u.id
           WHERE n.status = 'published' ORDER BY n.is_top DESC, n.created_at DESC LIMIT ? OFFSET ?""",
        size, offset,
    )
    return page_resp(rows, total)


# ============ 资产查询 ============


@router.get("/assets")
def portal_assets(request: Request, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    q = request.query_params
    keyword = q.get("keyword")
    category_id = q.get("category_id")
    _page, size, offset = page_of(request, 30)
    conds = ["a.status != 'scrapped'"]
    params: list = []
    if keyword:
        conds.append("(a.name LIKE ? OR a.asset_no LIKE ? OR a.brand LIKE ? OR a.model_spec LIKE ?)")
        params.extend([f"%{keyword}%"] * 4)
    if category_id:
        conds.append("a.category_id = ?")
        params.append(category_id)
    where = "WHERE " + " AND ".join(conds)
    base = """FROM asset a
      LEFT JOIN asset_category c ON a.category_id = c.id
      LEFT JOIN storage_area ar ON a.area_id = ar.id
      LEFT JOIN sys_user u ON a.owner_user_id = u.id
      LEFT JOIN sys_dept d ON a.dept_id = d.id"""
    total = one_row(db, f"SELECT COUNT(*) AS c FROM asset a {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT a.id, a.asset_no, a.name, a.brand, a.model_spec, a.status,
           c.name AS category_name, ar.name AS area_name, u.real_name AS owner_name, d.name AS dept_name,
           CASE WHEN a.owner_user_id = ? THEN 1 ELSE 0 END AS is_mine
           {base} {where} ORDER BY CASE WHEN a.status = 'in_stock' THEN 0 ELSE 1 END, a.id DESC LIMIT ? OFFSET ?""",
        user["id"], *params, size, offset,
    )
    for row in rows:
        row["can_borrow"] = (
            row["status"] == "in_stock"
            and not one_row(db, "SELECT id FROM asset_borrow WHERE asset_id = ? AND status IN ('pending','approved') LIMIT 1", row["id"])
        )
    return page_resp(rows, total)


# ============ 领用申请 ============


@router.post("/borrow-applies")
def borrow_apply(
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset_id = payload.get("asset_id")
    reason = payload.get("reason")
    if not asset_id or not reason:
        raise BizError("请选择资产并填写申请原因")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", asset_id)
    if not asset:
        raise BizError("资产不存在")
    if asset["status"] != "in_stock":
        raise BizError("该资产当前不在库，无法申请领用")
    if one_row(db, "SELECT id FROM asset_borrow WHERE asset_id = ? AND status IN ('pending','approved') LIMIT 1", asset_id):
        raise BizError("该资产已有进行中的领用申请")
    stage, dept_leader_id = _resolve_approval_stage(db, user)
    now = now_str()
    insert(
        db,
        """INSERT INTO asset_borrow (apply_no, asset_id, applicant_id, dept_id, reason, expect_return_date, status,
           current_stage, created_at) VALUES (?,?,?,?,?,?, 'pending', ?, ?)""",
        gen_borrow_no(db), asset["id"], user["id"], user["dept_id"], reason,
        payload.get("expect_return_date") or None, stage, now,
    )
    add_flow(db, asset["id"], "领用申请", f"{user['real_name']} 提交领用申请：{reason}", user)
    if stage == "dept":
        _notify_dept_leader(
            db, dept_leader_id, "部门资产申请待审批",
            f"{user['real_name']} 申请领用「{asset['name']}」（{asset['asset_no']}），请先进行部门审批。",
        )
    else:
        notify_role_with_im(
            db, "asset_admin", "新领用申请",
            f"{user['real_name']} 申请领用「{asset['name']}」（{asset['asset_no']}），请及时审批。",
            "approval", "borrow", asset["id"],
        )
    return ok()


# ============ 我的资产 ============


@router.get("/my-assets")
def my_assets(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = all_rows(
        db,
        """SELECT a.*, c.name AS category_name, ar.name AS area_name
           FROM asset a LEFT JOIN asset_category c ON a.category_id = c.id
           LEFT JOIN storage_area ar ON a.area_id = ar.id
           WHERE a.owner_user_id = ? AND a.status IN ('in_use', 'repair') ORDER BY a.id DESC""",
        user["id"],
    )
    pending = all_rows(
        db,
        """SELECT o.id AS transfer_id, o.asset_id, o.transfer_no, o.created_at
           FROM asset_transfer o WHERE o.to_user_id = ? AND o.status = 'pending_confirm'""",
        user["id"],
    )
    pmap = {p["asset_id"]: p for p in pending}
    for row in rows:
        row["pending_confirm"] = pmap.get(row["id"])
    return ok(rows)


@router.get("/pending-confirms")
def pending_confirms(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = all_rows(
        db,
        """SELECT o.id, o.asset_id, o.transfer_no, o.reason, o.created_at, a.asset_no, a.name AS asset_name,
           ap.real_name AS applicant_name
           FROM asset_transfer o JOIN asset a ON o.asset_id = a.id
           LEFT JOIN sys_user ap ON o.applicant_id = ap.id
           WHERE o.to_user_id = ? AND o.status = 'pending_confirm' ORDER BY o.id DESC""",
        user["id"],
    )
    return ok(rows)


@router.put("/transfer-confirms/{transfer_id}")
def transfer_confirm(transfer_id: str, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """签收调拨资产。"""
    o = one_row(db, "SELECT * FROM asset_transfer WHERE id = ?", path_id(transfer_id))
    if not o:
        raise BizError("调拨单不存在")
    if o["to_user_id"] != user["id"]:
        raise BizError("只有接收人本人可以签收")
    if o["status"] != "pending_confirm":
        raise BizError("该单据不待签收")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    if not asset or asset["status"] != "in_use":
        raise BizError("该资产当前状态已变化（可能已报废或归还），无法签收，请联系资产管理员处理")
    now = now_str()
    run(db, "UPDATE asset_transfer SET status = 'completed', completed_time = ? WHERE id = ?", now, o["id"])
    add_flow(db, o["asset_id"], "调拨签收", f"{user['real_name']} 已签收调拨资产（{o['transfer_no']}）", user)
    notify_user(
        db, o["applicant_id"], "调拨资产已签收",
        f"{user['real_name']} 已签收资产「{(asset or {}).get('name', '')}」（{o['transfer_no']}）。",
        "system", "transfer", o["id"],
    )
    return ok()


# ============ 申请进度 ============


@router.get("/my-applications")
def my_applications(request: Request, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    q = request.query_params
    type_ = q.get("type")
    status = q.get("status")
    _page, size, offset = page_of(request, 30)
    rows: list[dict] = []
    want_borrow = not type_ or type_ == "borrow"
    want_transfer = not type_ or type_ == "transfer"
    want_repair = not type_ or type_ == "repair"
    want_return = not type_ or type_ == "return"
    sp = [status] if status else []
    status_cond = "AND o.status = ?" if status else ""

    if want_borrow:
        for o in all_rows(
            db,
            f"""SELECT o.id, o.apply_no AS no, o.status, o.reason, o.expect_return_date, o.created_at,
               o.approve_remark, o.current_stage, o.asset_id, a.name AS asset_name, a.asset_no
               FROM asset_borrow o JOIN asset a ON o.asset_id = a.id
               WHERE o.applicant_id = ? {status_cond}""",
            user["id"], *sp,
        ):
            o["type"] = "borrow"
            o["type_name"] = "领用申请"
            rows.append(o)
    if want_transfer:
        for o in all_rows(
            db,
            f"""SELECT o.id, o.transfer_no AS no, o.status, o.reason, o.created_at, o.current_stage, o.asset_id,
               a.name AS asset_name, a.asset_no
               FROM asset_transfer o JOIN asset a ON o.asset_id = a.id
               WHERE o.applicant_id = ? {status_cond}""",
            user["id"], *sp,
        ):
            o["type"] = "transfer"
            o["type_name"] = "转移申请"
            rows.append(o)
    if want_repair:
        for o in all_rows(
            db,
            f"""SELECT o.id, o.order_no AS no, o.status, o.fault_desc AS reason, o.created_at, o.asset_id,
               a.name AS asset_name, a.asset_no
               FROM repair_order o JOIN asset a ON o.asset_id = a.id
               WHERE o.reporter_id = ? {status_cond}""",
            user["id"], *sp,
        ):
            o["type"] = "repair"
            o["type_name"] = "维修申请"
            rows.append(o)
    if want_return:
        for o in all_rows(
            db,
            f"""SELECT o.id, o.return_no AS no, o.status, o.reason, o.created_at, o.accept_remark, o.asset_id,
               a.name AS asset_name, a.asset_no
               FROM return_request o JOIN asset a ON o.asset_id = a.id
               WHERE o.applicant_id = ? {status_cond}""",
            user["id"], *sp,
        ):
            o["type"] = "return"
            o["type_name"] = "归还申请"
            rows.append(o)

    today = today_str()
    for r in rows:
        r["overdue_days"] = None
        if r["type"] == "borrow" and r["status"] == "issued" and r.get("expect_return_date") and r["expect_return_date"] < today:
            exp = parse_date(r["expect_return_date"])
            if exp:
                r["overdue_days"] = diff_days(date.today(), exp)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return page_resp(rows[offset:offset + size], len(rows))


# ============ 转移 / 维修 / 归还申请 ============


@router.post("/transfer-applies")
def transfer_apply(
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset_id = payload.get("asset_id")
    to_user_id = payload.get("to_user_id")
    to_area_id = payload.get("to_area_id")
    reason = payload.get("reason")
    if not asset_id or not reason:
        raise BizError("请选择资产并填写转移原因")
    if not to_user_id and not to_area_id:
        raise BizError("请选择接收人或目标存放区域")
    asset = _require_my_asset(db, user, asset_id, "in_use")
    if one_row(
        db, "SELECT id FROM asset_transfer WHERE asset_id = ? AND type = 'transfer' AND status = 'pending' LIMIT 1", asset_id
    ):
        raise BizError("该资产已有进行中的转移申请")
    if to_user_id:
        target = one_row(db, "SELECT * FROM sys_user WHERE id = ? AND status = 1", to_user_id)
        if not target:
            raise BizError("接收人不存在或已禁用")
        if target["id"] == user["id"]:
            raise BizError("接收人不能是自己")
    stage, dept_leader_id = _resolve_approval_stage(db, user)
    now = now_str()
    insert(
        db,
        """INSERT INTO asset_transfer (transfer_no, asset_id, type, applicant_id, from_user_id, to_user_id,
           from_area_id, to_area_id, reason, status, current_stage, created_at)
           VALUES (?,?,?,?,?,?,?,?,?, 'pending', ?, ?)""",
        gen_transfer_no(db), asset["id"], "transfer", user["id"], user["id"], to_user_id or None,
        asset["area_id"], to_area_id or None, reason, stage, now,
    )
    add_flow(db, asset["id"], "转移申请", f"{user['real_name']} 提交转移申请：{reason}", user)
    if stage == "dept":
        _notify_dept_leader(
            db, dept_leader_id, "部门资产转移待审批",
            f"{user['real_name']} 申请转移资产「{asset['name']}」（{asset['asset_no']}），请先进行部门审批。",
        )
    else:
        notify_role_with_im(
            db, "asset_admin", "新转移申请",
            f"{user['real_name']} 申请转移资产「{asset['name']}」（{asset['asset_no']}），请审批。",
            "approval", "transfer", asset["id"],
        )
    return ok()


# ============ 我的审批（部门负责人） ============


@router.get("/my-approvals")
def my_approvals(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """待我部门审批的单据（领用 + 转移）。"""
    rows: list[dict] = []
    for o in all_rows(
        db,
        """SELECT o.id, o.apply_no AS no, 'borrow' AS type, '领用申请' AS type_name, o.reason,
           o.expect_return_date, o.created_at, o.current_stage, a.name AS asset_name, a.asset_no, u.real_name AS applicant_name
           FROM asset_borrow o JOIN asset a ON o.asset_id = a.id JOIN sys_user u ON o.applicant_id = u.id
           WHERE o.status = 'pending' AND o.current_stage = 'dept' AND o.applicant_id != ?
           AND o.applicant_id IN (SELECT id FROM sys_user WHERE dept_id IN (SELECT id FROM sys_dept WHERE leader_user_id = ?))""",
        user["id"], user["id"],
    ):
        rows.append(o)
    for o in all_rows(
        db,
        """SELECT o.id, o.transfer_no AS no, 'transfer' AS type, '转移申请' AS type_name, o.reason,
           NULL AS expect_return_date, o.created_at, o.current_stage, a.name AS asset_name, a.asset_no, u.real_name AS applicant_name
           FROM asset_transfer o JOIN asset a ON o.asset_id = a.id JOIN sys_user u ON o.applicant_id = u.id
           WHERE o.type = 'transfer' AND o.status = 'pending' AND o.current_stage = 'dept' AND o.applicant_id != ?
           AND o.applicant_id IN (SELECT id FROM sys_user WHERE dept_id IN (SELECT id FROM sys_dept WHERE leader_user_id = ?))""",
        user["id"], user["id"],
    ):
        rows.append(o)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return ok(rows)


def _assert_dept_approver(db: Session, user: dict, applicant_id) -> None:
    row = one_row(
        db,
        """SELECT id FROM sys_user WHERE id = ? AND dept_id IN
           (SELECT id FROM sys_dept WHERE leader_user_id = ?)""",
        applicant_id, user["id"],
    )
    if not row:
        raise BizError("仅该申请人的部门负责人可以审批")


@router.put("/approvals/borrow/{borrow_id}")
def dept_approve_borrow(
    borrow_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    o = one_row(db, "SELECT * FROM asset_borrow WHERE id = ?", path_id(borrow_id))
    if not o:
        raise BizError("申请单不存在")
    if o["status"] != "pending" or o["current_stage"] != "dept":
        raise BizError("该申请不处于部门审批环节")
    _assert_dept_approver(db, user, o["applicant_id"])
    action = payload.get("action")
    if action not in ("approve", "reject"):
        raise BizError("操作不合法")
    remark = payload.get("remark") or ("部门同意" if action == "approve" else "部门不同意")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    now = now_str()
    if action == "approve":
        run(
            db,
            "UPDATE asset_borrow SET current_stage = 'admin', dept_approver_id = ?, dept_approve_time = ?, dept_approve_remark = ? WHERE id = ?",
            user["id"], now, remark, o["id"],
        )
        add_flow(db, o["asset_id"], "领用审批", f"部门负责人 {user['real_name']} 审批通过", user)
    else:
        run(
            db,
            "UPDATE asset_borrow SET status = 'rejected', dept_approver_id = ?, dept_approve_time = ?, dept_approve_remark = ? WHERE id = ?",
            user["id"], now, remark, o["id"],
        )
        add_flow(db, o["asset_id"], "领用审批", f"部门负责人 {user['real_name']} 审批拒绝（{remark}）", user)
    if action == "approve":
        applicant = one_row(db, "SELECT real_name FROM sys_user WHERE id = ?", o["applicant_id"])
        notify_role_with_im(
            db, "asset_admin", "新领用申请（部门已批）",
            f"{(applicant or {}).get('real_name', '')} 申请领用「{(asset or {}).get('name')}」（{(asset or {}).get('asset_no')}）已经部门审批，请审核发放。",
            "approval", "borrow", o["id"],
        )
    else:
        notify_user(db, o["applicant_id"], "领用申请被拒绝", f"您的领用申请（{o['apply_no']}）未通过部门审批：{remark}",
                    "approval", "borrow", o["id"])
    return ok()


@router.put("/approvals/transfer/{transfer_id}")
def dept_approve_transfer(
    transfer_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    o = one_row(db, "SELECT * FROM asset_transfer WHERE id = ?", path_id(transfer_id))
    if not o:
        raise BizError("申请单不存在")
    if o["type"] != "transfer" or o["status"] != "pending" or o["current_stage"] != "dept":
        raise BizError("该申请不处于部门审批环节")
    _assert_dept_approver(db, user, o["applicant_id"])
    action = payload.get("action")
    if action not in ("approve", "reject"):
        raise BizError("操作不合法")
    remark = payload.get("remark") or ("部门同意" if action == "approve" else "部门不同意")
    asset = one_row(db, "SELECT * FROM asset WHERE id = ?", o["asset_id"])
    now = now_str()
    if action == "approve":
        run(
            db,
            "UPDATE asset_transfer SET current_stage = 'admin', dept_approver_id = ?, dept_approve_time = ?, dept_approve_remark = ? WHERE id = ?",
            user["id"], now, remark, o["id"],
        )
        add_flow(db, o["asset_id"], "转移审批", f"部门负责人 {user['real_name']} 审批通过", user)
    else:
        run(
            db,
            "UPDATE asset_transfer SET status = 'rejected', dept_approver_id = ?, dept_approve_time = ?, dept_approve_remark = ? WHERE id = ?",
            user["id"], now, remark, o["id"],
        )
        add_flow(db, o["asset_id"], "转移审批", f"部门负责人 {user['real_name']} 审批拒绝（{remark}）", user)
    if action == "approve":
        applicant = one_row(db, "SELECT real_name FROM sys_user WHERE id = ?", o["applicant_id"])
        notify_role_with_im(
            db, "asset_admin", "新转移申请（部门已批）",
            f"{(applicant or {}).get('real_name', '')} 申请转移「{(asset or {}).get('name')}」（{(asset or {}).get('asset_no')}）已经部门审批，请审核。",
            "approval", "transfer", o["id"],
        )
    else:
        notify_user(db, o["applicant_id"], "转移申请被拒绝", f"您的转移申请（{o['transfer_no']}）未通过部门审批：{remark}",
                    "approval", "transfer", o["id"])
    return ok()


@router.post("/repair-applies")
def repair_apply(
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset_id = payload.get("asset_id")
    fault_desc = payload.get("fault_desc")
    if not asset_id or not fault_desc:
        raise BizError("请选择资产并描述故障")
    asset = _require_my_asset(db, user, asset_id, "in_use")
    if one_row(db, "SELECT id FROM repair_order WHERE asset_id = ? AND status IN ('pending','repairing') LIMIT 1", asset_id):
        raise BizError("该资产已有进行中的维修工单")
    now = now_str()
    insert(
        db,
        "INSERT INTO repair_order (order_no, asset_id, reporter_id, fault_desc, status, created_at) VALUES (?,?,?,?, 'pending', ?)",
        gen_repair_no(db), asset["id"], user["id"], fault_desc, now,
    )
    add_flow(db, asset["id"], "报修", f"{user['real_name']} 报修：{fault_desc}", user)
    notify_role_with_im(
        db, "asset_admin", "新维修工单",
        f"{user['real_name']} 报修资产「{asset['name']}」（{asset['asset_no']}）：{fault_desc}",
        "repair", "repair", asset["id"],
    )
    # 打通规范 §3.2：异步推送 YiDesk 建单（开关开启时），失败进重试队列，不阻塞本地流程
    if get_settings(db).get("ams_push_to_yidesk") == "on":
        order = one_row(
            db,
            "SELECT id, order_no FROM repair_order WHERE asset_id = ? AND status = 'pending' ORDER BY id DESC LIMIT 1",
            asset["id"],
        )
        if order:
            body = {
                "title": f"{asset['name']} 报修：{fault_desc}"[:200],
                "description": fault_desc,
                "category": map_category(fault_desc),
                "asset_tag": asset["asset_no"],
                "requester_name": user["real_name"],
                "external_ref": order["order_no"],
                "custom_fields": {"ams_repair_no": order["order_no"], "fault_desc": fault_desc},
            }
            if user.get("email"):
                body["requester_email"] = user["email"]
            enqueue_outbox(db, "yidesk_ticket", {"repair_id": order["id"], "body": body})
    return ok()


@router.post("/return-applies")
def return_apply(
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset_id = payload.get("asset_id")
    reason = payload.get("reason")
    if not asset_id:
        raise BizError("请选择要归还的资产")
    asset = _require_my_asset(db, user, asset_id, "in_use")
    if one_row(db, "SELECT id FROM return_request WHERE asset_id = ? AND status = 'pending' LIMIT 1", asset_id):
        raise BizError("该资产已有进行中的归还申请")
    now = now_str()
    borrow = one_row(
        db,
        "SELECT id FROM asset_borrow WHERE asset_id = ? AND applicant_id = ? AND status = 'issued' ORDER BY id DESC LIMIT 1",
        asset_id, user["id"],
    )
    insert(
        db,
        """INSERT INTO return_request (return_no, asset_id, applicant_id, borrow_id, reason, status, created_at)
           VALUES (?,?,?,?,?, 'pending', ?)""",
        gen_return_no(db), asset["id"], user["id"], (borrow or {}).get("id"), reason or "个人申请归还", now,
    )
    run(db, "UPDATE asset SET status = 'return_pending', updated_at = ? WHERE id = ?", now, asset["id"])
    add_flow(db, asset["id"], "归还申请", f"{user['real_name']} 提交归还申请：{reason or '个人申请归还'}", user)
    notify_role_with_im(
        db, "asset_admin", "新归还申请",
        f"{user['real_name']} 申请归还资产「{asset['name']}」（{asset['asset_no']}），请验收。",
        "approval", "return", asset["id"],
    )
    return ok()


# ============ 耗材领用（员工端） ============


@router.get("/consumables")
def portal_consumables(request: Request, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """耗材目录（在售启用项）。"""
    keyword = request.query_params.get("keyword")
    conds = ["c.status = 1"]
    params: list = []
    if keyword:
        conds.append("c.name LIKE ?")
        params.append(f"%{keyword}%")
    rows = all_rows(
        db,
        f"""SELECT c.id, c.name, c.ctype, c.unit, c.stock, c.price,
           CASE WHEN c.stock <= 0 THEN 1 ELSE 0 END AS sold_out
           FROM consumable c WHERE {' AND '.join(conds)} ORDER BY c.ctype, c.id""",
        *params,
    )
    return ok(rows)


@router.post("/consumable-applies")
def consumable_apply(
    payload: dict = Body(default={}),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """自助领用：直接扣减库存并登记。"""
    consumable_id = payload.get("consumable_id")
    qty = parse_int(payload.get("quantity"), 0)
    if not consumable_id or qty <= 0 or qty > 999:
        raise BizError("请选择耗材并填写 1-999 的领用数量")
    c = one_row(db, "SELECT * FROM consumable WHERE id = ? AND status = 1", consumable_id)
    if not c:
        raise BizError("耗材不存在或已停用")
    if qty > c["stock"]:
        raise BizError(f"库存不足：当前仅剩 {c['stock']} {c['unit']}")
    now = now_str()
    res = run(
        db,
        "UPDATE consumable SET stock = stock - ?, updated_at = ? WHERE id = ? AND status = 1 AND stock >= ?",
        qty, now, c["id"], qty,
    )
    if (res.rowcount or 0) == 0:
        raise BizError(f"库存不足：当前仅剩 {c['stock']} {c['unit']}")
    insert(
        db,
        """INSERT INTO consumable_record (consumable_id, type, quantity, applicant_id, dept_id, operator_id, remark, created_at)
           VALUES (?, 'out', ?, ?, ?, ?, ?, ?)""",
        c["id"], qty, user["id"], user["dept_id"], user["id"], payload.get("reason") or "员工自助领用", now,
    )
    new_stock = scalar(db, "SELECT stock FROM consumable WHERE id = ?", c["id"])
    reason = payload.get("reason")
    notify_role_with_im(
        db, "asset_admin", "耗材领用登记",
        f"{user['real_name']} 自助领用「{c['name']}」× {qty} {c['unit']}" + (f"（{reason}）" if reason else "") + f"，剩余库存 {new_stock}。",
        "system", "consumable", c["id"],
    )
    return ok({"stock": new_stock})


@router.get("/my-consumables")
def my_consumables(request: Request, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    _page, size, offset = page_of(request, 30)
    total = one_row(db, "SELECT COUNT(*) AS c FROM consumable_record WHERE applicant_id = ?", user["id"])["c"]
    rows = all_rows(
        db,
        """SELECT cr.*, c.name AS consumable_name, c.unit
           FROM consumable_record cr JOIN consumable c ON cr.consumable_id = c.id
           WHERE cr.applicant_id = ? ORDER BY cr.id DESC LIMIT ? OFFSET ?""",
        user["id"], size, offset,
    )
    return page_resp(rows, total)
