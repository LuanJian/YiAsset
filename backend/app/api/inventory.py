"""资产盘点：任务创建、核对（扫码/明细）、完成、盘盈、差异处理、拍照留痕、导出。"""

from __future__ import annotations

import os
import secrets
import time

from fastapi import APIRouter, Body, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from app.core.clock import now_str
from app.core.config import UPLOADS_DIR, get_config
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, path_id
from app.core.sql import all_rows, insert, one_row, run
from app.services.excel import build_xlsx, xlsx_response
from app.services.filetype import IMAGE_TYPES, detect_upload
from app.services.helpers import add_flow, gen_task_no, notify_user, scope_dept_cond
from app.services.im import notify_role_with_im

router = APIRouter()

PHOTO_DIR = UPLOADS_DIR / "inventory"
RESULT_TEXT = {"pending": "未盘", "normal": "正常", "abnormal": "位置异常", "missing": "未找到"}


def _recount_task(db: Session, task_id) -> None:
    counts = one_row(
        db,
        """SELECT COUNT(*) AS total,
           SUM(CASE WHEN result = 'normal' THEN 1 ELSE 0 END) AS normal,
           SUM(CASE WHEN result IN ('abnormal','missing') THEN 1 ELSE 0 END) AS abnormal,
           SUM(CASE WHEN result = 'pending' THEN 1 ELSE 0 END) AS pending
           FROM inventory_item WHERE task_id = ?""",
        task_id,
    )
    run(
        db,
        "UPDATE inventory_task SET total_count = ?, normal_count = ?, abnormal_count = ?, pending_count = ? WHERE id = ?",
        counts["total"], counts["normal"] or 0, counts["abnormal"] or 0, counts["pending"] or 0, task_id,
    )


def _assert_item_in_scope(db: Session, user: dict, asset_id) -> None:
    dept_id = (one_row(db, "SELECT dept_id FROM asset WHERE id = ?", asset_id) or {}).get("dept_id")
    md = user.get("managed_depts")
    if md and (dept_id is None or int(dept_id) not in [int(x) for x in md]):
        raise BizError("该盘点明细的资产不在您的分管范围内")


def _assert_task_in_scope(db: Session, user: dict, task_id) -> None:
    """任务级写操作（完成/取消/删除）：分管管理员只能操作明细全部落在分管范围内的任务。"""
    md = user.get("managed_depts")
    if user.get("role_code") == "sys_admin" or not md:
        return
    depts = [int(x) for x in md]
    placeholders = ",".join("?" * len(depts))
    row = one_row(
        db,
        f"""SELECT COUNT(*) AS total,
           SUM(CASE WHEN a.dept_id IN ({placeholders}) THEN 1 ELSE 0 END) AS inside
           FROM inventory_item i JOIN asset a ON i.asset_id = a.id WHERE i.task_id = ?""",
        *depts, task_id,
    )
    total = (row or {}).get("total") or 0
    inside = (row or {}).get("inside") or 0
    if total == 0 or inside != total:
        raise BizError("该盘点任务包含您分管范围外的资产，无法操作")


@router.get("/tasks")
def list_tasks(request: Request, user: dict = Depends(require_perm("inventory:manage")), db: Session = Depends(get_db)):
    q = request.query_params
    status = q.get("status")
    keyword = q.get("keyword")
    _page, size, offset = page_of(request, 30)
    conds: list[str] = []
    params: list = []
    if status:
        conds.append("t.status = ?")
        params.append(status)
    if keyword:
        conds.append("(t.task_no LIKE ? OR t.name LIKE ?)")
        params.extend([f"%{keyword}%"] * 2)
    scope = scope_dept_cond(user, "a.dept_id")
    if scope:
        conds.append(
            f"EXISTS (SELECT 1 FROM inventory_item i JOIN asset a ON i.asset_id = a.id WHERE i.task_id = t.id AND {scope[0]})"
        )
        params.extend(scope[1])
    where = "WHERE " + " AND ".join(conds) if conds else ""
    total = one_row(db, f"SELECT COUNT(*) AS c FROM inventory_task t {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT t.*, u.real_name AS creator_name, tu.real_name AS target_user_name,
           (SELECT COUNT(*) FROM inventory_item i WHERE i.task_id = t.id) AS item_count
           FROM inventory_task t LEFT JOIN sys_user u ON t.creator_id = u.id
           LEFT JOIN sys_user tu ON t.target_user_id = tu.id
           {where} ORDER BY t.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(rows, total)


@router.post("/tasks")
def create_task(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("inventory:manage")),
    db: Session = Depends(get_db),
):
    """创建盘点任务：按范围快照资产明细。"""
    name = payload.get("name")
    scope = payload.get("scope")
    category_id = payload.get("category_id")
    area_id = payload.get("area_id")
    user_id = payload.get("user_id")
    remark = payload.get("remark")
    if not name:
        raise BizError("请填写任务名称")
    if scope not in ("all", "category", "area", "user"):
        raise BizError("盘点范围不合法")
    if scope == "category" and not category_id:
        raise BizError("请选择分类")
    if scope == "area" and not area_id:
        raise BizError("请选择区域")
    if scope == "user" and not user_id:
        raise BizError("请选择使用人")
    conds = ["a.status NOT IN ('scrapped', 'scrap_pending')"]
    params: list = []
    if scope == "category":
        sub_ids = [x["id"] for x in all_rows(db, "SELECT id FROM asset_category WHERE parent_id = ?", category_id)]
        ids = [category_id, *sub_ids]
        conds.append("a.category_id IN (" + ",".join("?" * len(ids)) + ")")
        params.extend(ids)
    if scope == "area":
        conds.append("a.area_id = ?")
        params.append(area_id)
    if scope == "user":
        conds.append("a.owner_user_id = ?")
        params.append(user_id)
    dept_scope = scope_dept_cond(user, "a.dept_id")
    if dept_scope:
        conds.append(dept_scope[0])
        params.extend(dept_scope[1])
    assets = all_rows(db, f"SELECT id, area_id, owner_user_id FROM asset a WHERE {' AND '.join(conds)}", *params)
    if not assets:
        raise BizError("所选范围内没有可盘点的资产")
    now = now_str()
    task_id = insert(
        db,
        """INSERT INTO inventory_task (task_no, name, scope, category_id, area_id, target_user_id, status, creator_id,
           start_time, total_count, normal_count, abnormal_count, pending_count, remark, created_at)
           VALUES (?,?,?,?,?,?, 'in_progress', ?, ?, ?, 0, 0, ?, ?, ?)""",
        gen_task_no(db), name, scope,
        category_id if scope == "category" else None,
        area_id if scope == "area" else None,
        user_id if scope == "user" else None,
        user["id"], now, len(assets), len(assets), remark or None, now,
    )
    for a in assets:
        insert(
            db,
            "INSERT INTO inventory_item (task_id, asset_id, expected_area_id, result) VALUES (?,?,?, 'pending')",
            task_id, a["id"], a["area_id"],
        )
    for owner_id in dict.fromkeys(a["owner_user_id"] for a in assets if a["owner_user_id"]):
        notify_user(db, owner_id, "盘点任务通知", f"盘点任务「{name}」已创建，请配合核对你名下的资产。",
                    "inventory", "inventory", task_id)
    return ok()


def create_user_inventory(db: Session, operator: dict, target_user: dict, reason: str | None) -> dict | None:
    """离职异动盘点：为目标用户名下在用/维修资产生成专项盘点任务（供用户禁用流程调用）。"""
    assets = all_rows(
        db,
        """SELECT id, area_id, owner_user_id FROM asset
           WHERE owner_user_id = ? AND status IN ('in_use', 'repair', 'return_pending')""",
        target_user["id"],
    )
    if not assets:
        return None
    name = f"离职异动盘点-{target_user['real_name']}"
    now = now_str()
    task_id = insert(
        db,
        """INSERT INTO inventory_task (task_no, name, scope, target_user_id, status, creator_id, start_time,
           total_count, normal_count, abnormal_count, pending_count, remark, created_at)
           VALUES (?,?, 'user', ?, 'in_progress', ?, ?, ?, 0, 0, ?, ?, ?)""",
        gen_task_no(db), name, target_user["id"], operator["id"], now, len(assets), len(assets),
        reason or "人员异动专项盘点", now,
    )
    for a in assets:
        insert(
            db,
            "INSERT INTO inventory_item (task_id, asset_id, expected_area_id, result) VALUES (?,?,?, 'pending')",
            task_id, a["id"], a["area_id"],
        )
    notify_role_with_im(
        db, "asset_admin", "离职异动盘点已创建",
        f"{target_user['real_name']} {reason or '人员异动'}，已自动创建专项盘点任务「{name}」（{len(assets)} 件资产），请尽快核对。",
        "inventory", "inventory", task_id,
    )
    return {"taskId": task_id, "count": len(assets)}


@router.get("/tasks/{task_id}")
def task_detail(task_id: str, request: Request, user: dict = Depends(require_perm("inventory:manage")), db: Session = Depends(get_db)):
    t = one_row(
        db,
        """SELECT t.*, u.real_name AS creator_name FROM inventory_task t
           LEFT JOIN sys_user u ON t.creator_id = u.id WHERE t.id = ?""",
        path_id(task_id),
    )
    if not t:
        raise BizError("任务不存在")
    result = request.query_params.get("result")
    conds = ["i.task_id = ?"]
    params: list = [t["id"]]
    if result:
        conds.append("i.result = ?")
        params.append(result)
    scope = scope_dept_cond(user, "a.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    items = all_rows(
        db,
        f"""SELECT i.*, a.asset_no, a.name AS asset_name, a.brand, a.model_spec, a.status AS asset_status,
           ea.name AS expected_area_name, aa.name AS actual_area_name
           FROM inventory_item i JOIN asset a ON i.asset_id = a.id
           LEFT JOIN storage_area ea ON i.expected_area_id = ea.id
           LEFT JOIN storage_area aa ON i.actual_area_id = aa.id
           WHERE {' AND '.join(conds)} ORDER BY a.asset_no""",
        *params,
    )
    return ok({"task": t, "items": items})


@router.post("/tasks/{task_id}/check")
def check_item(
    task_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("inventory:manage")),
    db: Session = Depends(get_db),
):
    """盘点核对：支持 item_id 或扫码枪输入的 asset_no。"""
    t = one_row(db, "SELECT * FROM inventory_task WHERE id = ?", path_id(task_id))
    if not t:
        raise BizError("任务不存在")
    if t["status"] != "in_progress":
        raise BizError("任务已结束，无法继续盘点")
    asset_no = payload.get("asset_no")
    item_id = payload.get("item_id")
    result = payload.get("result")
    remark = payload.get("remark")
    actual_area_id = payload.get("actual_area_id")
    if result not in ("normal", "abnormal", "missing"):
        raise BizError("盘点结果不合法")
    item = None
    if asset_no:
        asset = one_row(db, "SELECT id FROM asset WHERE asset_no = ?", str(asset_no).strip())
        if not asset:
            raise BizError(f"资产编号「{asset_no}」不存在")
        item = one_row(db, "SELECT * FROM inventory_item WHERE task_id = ? AND asset_id = ?", t["id"], asset["id"])
        if not item:
            raise BizError("该资产不在本次盘点范围内")
    elif item_id:
        item = one_row(db, "SELECT * FROM inventory_item WHERE id = ? AND task_id = ?", item_id, t["id"])
        if not item:
            raise BizError("盘点明细不存在")
    else:
        raise BizError("请提供明细或资产编号")
    _assert_item_in_scope(db, user, item["asset_id"])
    if item["result"] != "pending" and result == item["result"]:
        raise BizError("该明细已是该结果")
    now = now_str()
    run(
        db,
        "UPDATE inventory_item SET result = ?, actual_area_id = ?, checker_id = ?, checked_at = ?, remark = ? WHERE id = ?",
        result, actual_area_id or None, user["id"], now, remark or None, item["id"],
    )
    if result == "abnormal" and actual_area_id:
        run(db, "UPDATE asset SET area_id = ?, updated_at = ? WHERE id = ?", actual_area_id, now, item["asset_id"])
        add_flow(db, item["asset_id"], "盘点更正", "盘点发现实际位置与台账不符，已更正存放区域", user)
    if result == "missing":
        add_flow(db, item["asset_id"], "盘点异常", f"盘点任务 {t['task_no']} 中未找到该资产", user)
    _recount_task(db, t["id"])
    return ok()


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: str, user: dict = Depends(require_perm("inventory:manage")), db: Session = Depends(get_db)):
    """完成盘点：未找到/未处理的位置异常自动生成差异处理单。"""
    t = one_row(db, "SELECT * FROM inventory_task WHERE id = ?", path_id(task_id))
    if not t:
        raise BizError("任务不存在")
    if t["status"] != "in_progress":
        raise BizError("任务已结束")
    _assert_task_in_scope(db, user, t["id"])
    now = now_str()
    run(db, "UPDATE inventory_task SET status = 'completed', end_time = ? WHERE id = ?", now, t["id"])
    diffs = all_rows(
        db,
        """SELECT i.id AS item_id, i.asset_id, i.result FROM inventory_item i
           WHERE i.task_id = ? AND (i.result = 'missing' OR (i.result = 'abnormal' AND i.actual_area_id IS NULL))""",
        t["id"],
    )
    for d in diffs:
        insert(
            db,
            "INSERT INTO inventory_diff (task_id, asset_id, diff_type, handle_status, created_at) VALUES (?,?,?, 'pending', ?)",
            t["id"], d["asset_id"], "missing" if d["result"] == "missing" else "abnormal", now,
        )
    return ok()


@router.post("/tasks/{task_id}/surplus")
def register_surplus(
    task_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("inventory:manage")),
    db: Session = Depends(get_db),
):
    """盘盈登记：扫到不在盘点范围内的在册资产。"""
    t = one_row(db, "SELECT * FROM inventory_task WHERE id = ?", path_id(task_id))
    if not t:
        raise BizError("任务不存在")
    if t["status"] != "in_progress":
        raise BizError("任务已结束，无法登记盘盈")
    asset_no = str(payload.get("asset_no") or "").strip()
    if not asset_no:
        raise BizError("请提供资产编号")
    asset = one_row(db, "SELECT * FROM asset WHERE asset_no = ? AND status NOT IN ('scrapped', 'scrap_pending')", asset_no)
    if not asset:
        raise BizError(f"资产编号「{asset_no}」不存在或已报废")
    _assert_item_in_scope(db, user, asset["id"])
    if one_row(db, "SELECT id FROM inventory_item WHERE task_id = ? AND asset_id = ?", t["id"], asset["id"]):
        raise BizError("该资产在本次盘点范围内，请直接盘点核对")
    if one_row(db, "SELECT id FROM inventory_diff WHERE task_id = ? AND asset_id = ? AND diff_type = 'surplus'", t["id"], asset["id"]):
        raise BizError("该资产已登记过盘盈")
    now = now_str()
    insert(
        db,
        """INSERT INTO inventory_diff (task_id, asset_id, diff_type, handle_status, handle_remark, created_at)
           VALUES (?,?, 'surplus', 'pending', ?, ?)""",
        t["id"], asset["id"], payload.get("remark") or f"盘点范围外发现资产（{asset['asset_no']}）", now,
    )
    add_flow(db, asset["id"], "盘点异常", f"盘点任务 {t['task_no']} 登记盘盈（台账范围外发现）", user)
    return ok()


@router.put("/diffs/{diff_id}/handle")
def handle_diff(
    diff_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("inventory:manage")),
    db: Session = Depends(get_db),
):
    """差异处理：找回 / 转报废申请 / 关闭确认。"""
    d = one_row(db, "SELECT * FROM inventory_diff WHERE id = ?", path_id(diff_id))
    if not d:
        raise BizError("差异记录不存在")
    if d["handle_status"] != "pending":
        raise BizError("该差异已处理")
    _assert_item_in_scope(db, user, d["asset_id"])
    handle_status = payload.get("handle_status")
    handle_remark = payload.get("handle_remark")
    if handle_status not in ("recovered", "scrap_apply", "closed"):
        raise BizError("处理方式不合法（recovered/scrap_apply/closed）")
    item = one_row(db, "SELECT * FROM inventory_item WHERE task_id = ? AND asset_id = ?", d["task_id"], d["asset_id"])
    now = now_str()
    run(
        db,
        "UPDATE inventory_diff SET handle_status = ?, handle_remark = ?, handler_id = ?, handle_time = ? WHERE id = ?",
        handle_status, handle_remark or None, user["id"], now, d["id"],
    )
    if d["diff_type"] == "missing" and handle_status == "recovered" and item:
        run(
            db,
            "UPDATE inventory_item SET result = 'normal', checker_id = ?, checked_at = ?, remark = ? WHERE id = ?",
            user["id"], now, handle_remark or "差异处理找回", item["id"],
        )
        _recount_task(db, d["task_id"])
        add_flow(db, d["asset_id"], "盘点更正", "盘点差异处理：资产已找回", user)
    if handle_status == "scrap_apply" and d["diff_type"] == "missing":
        asset = one_row(db, "SELECT * FROM asset WHERE id = ?", d["asset_id"])
        if asset and asset["status"] not in ("scrapped", "scrap_pending"):
            insert(
                db,
                """INSERT INTO scrap_record (asset_id, reason, remark, operator_id, scrap_date, disposal_type,
                   approve_status, from_status, created_at) VALUES (?,?,?,?,?,?, 'pending', ?, ?)""",
                d["asset_id"], f"盘点未找到（任务 {d['task_id']} 差异处理）", handle_remark or None,
                user["id"], now, "报废", asset["status"], now,
            )
            run(db, "UPDATE asset SET status = 'scrap_pending', updated_at = ? WHERE id = ?", now, asset["id"])
            add_flow(db, d["asset_id"], "报废申请", "盘点差异处理：未找到资产转报废申请", user)
            notify_role_with_im(
                db, "sys_admin", "新报废审批待处理",
                f"盘点差异处理生成报废申请：资产「{asset['name']}」（{asset['asset_no']}）盘点未找到。",
                "approval", "scrap", asset["id"],
            )
    if handle_status == "closed":
        add_flow(db, d["asset_id"], "盘点异常", f"盘点差异已确认关闭：{handle_remark or '无补充说明'}", user)
    return ok()


@router.get("/tasks/{task_id}/diffs")
def task_diffs(task_id: str, user: dict = Depends(require_perm("inventory:manage")), db: Session = Depends(get_db)):
    rows = all_rows(
        db,
        """SELECT d.*, a.asset_no, a.name AS asset_name, a.status AS asset_status,
           ea.name AS expected_area_name, u.real_name AS handler_name
           FROM inventory_diff d JOIN asset a ON d.asset_id = a.id
           LEFT JOIN inventory_item i ON i.task_id = d.task_id AND i.asset_id = d.asset_id
           LEFT JOIN storage_area ea ON i.expected_area_id = ea.id
           LEFT JOIN sys_user u ON d.handler_id = u.id
           WHERE d.task_id = ? ORDER BY d.id""",
        path_id(task_id),
    )
    md = user.get("managed_depts")
    if user.get("role_code") == "sys_admin" or not md:
        return ok(rows)
    visible = []
    for d in rows:
        dept_id = (one_row(db, "SELECT dept_id FROM asset WHERE id = ?", d["asset_id"]) or {}).get("dept_id")
        if dept_id is not None and int(dept_id) in [int(x) for x in md]:
            visible.append(d)
    return ok(visible)


@router.post("/items/{item_id}/photo")
def upload_photo(
    item_id: str,
    file: UploadFile | None = File(default=None),
    user: dict = Depends(require_perm("inventory:manage")),
    db: Session = Depends(get_db),
):
    """盘点明细拍照留痕。"""
    item = one_row(db, "SELECT * FROM inventory_item WHERE id = ?", path_id(item_id))
    if not item:
        raise BizError("盘点明细不存在")
    _assert_item_in_scope(db, user, item["asset_id"])
    if not file:
        raise BizError("请选择照片")
    limit = get_config().upload_max_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise BizError("文件大小超过限制")
    ext, _mime = detect_upload(file.filename, data, IMAGE_TYPES, "JPG / PNG / GIF / WEBP 图片")
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    fname = f"{int(time.time() * 1000)}-{secrets.token_hex(12)}.{ext}"
    (PHOTO_DIR / fname).write_bytes(data)
    photo_path = f"/uploads/inventory/{fname}"
    if item.get("photo_path"):
        try:
            (PHOTO_DIR / os.path.basename(item["photo_path"])).unlink()
        except OSError:
            pass
    run(db, "UPDATE inventory_item SET photo_path = ? WHERE id = ?", photo_path, item["id"])
    return ok({"photo_path": photo_path})


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str, user: dict = Depends(require_perm("inventory:manage")), db: Session = Depends(get_db)):
    """取消盘点。"""
    t = one_row(db, "SELECT * FROM inventory_task WHERE id = ?", path_id(task_id))
    if not t:
        raise BizError("任务不存在")
    if t["status"] != "in_progress":
        raise BizError("仅进行中的任务可取消")
    _assert_task_in_scope(db, user, t["id"])
    run(db, "UPDATE inventory_task SET status = 'cancelled', end_time = ? WHERE id = ?", now_str(), t["id"])
    return ok()


@router.delete("/tasks/{task_id}")
def delete_task(task_id: str, user: dict = Depends(require_perm("inventory:manage")), db: Session = Depends(get_db)):
    t = one_row(db, "SELECT * FROM inventory_task WHERE id = ?", path_id(task_id))
    if not t:
        raise BizError("任务不存在")
    if t["status"] == "in_progress":
        raise BizError("进行中的任务请先取消再删除")
    _assert_task_in_scope(db, user, t["id"])
    # 级联清理：差异记录、明细及盘点照片文件
    for it in all_rows(db, "SELECT photo_path FROM inventory_item WHERE task_id = ?", t["id"]):
        if it.get("photo_path"):
            try:
                (PHOTO_DIR / os.path.basename(it["photo_path"])).unlink()
            except OSError:
                pass
    run(db, "DELETE FROM inventory_diff WHERE task_id = ?", t["id"])
    run(db, "DELETE FROM inventory_item WHERE task_id = ?", t["id"])
    run(db, "DELETE FROM inventory_task WHERE id = ?", t["id"])
    return ok()


@router.get("/tasks/{task_id}/export")
def export_task(task_id: str, user: dict = Depends(require_perm("inventory:manage")), db: Session = Depends(get_db)):
    """盘点结果导出。"""
    t = one_row(db, "SELECT * FROM inventory_task WHERE id = ?", path_id(task_id))
    if not t:
        raise BizError("任务不存在")
    scope = scope_dept_cond(user, "a.dept_id")
    extra, extra_params = ("", [])
    if scope:
        extra, extra_params = (f" AND {scope[0]}", list(scope[1]))
    items = all_rows(
        db,
        f"""SELECT i.*, a.asset_no, a.name AS asset_name, ea.name AS expected_area_name, aa.name AS actual_area_name
           FROM inventory_item i JOIN asset a ON i.asset_id = a.id
           LEFT JOIN storage_area ea ON i.expected_area_id = ea.id
           LEFT JOIN storage_area aa ON i.actual_area_id = aa.id
           WHERE i.task_id = ? {extra} ORDER BY a.asset_no""",
        t["id"], *extra_params,
    )
    headers = ["资产编号", "资产名称", "预期区域", "实际区域", "盘点结果", "盘点人", "备注"]
    data = []
    for i in items:
        checker = one_row(db, "SELECT real_name FROM sys_user WHERE id = ?", i["checker_id"]) if i.get("checker_id") else None
        data.append([
            i["asset_no"], i["asset_name"], i["expected_area_name"] or "", i["actual_area_name"] or "",
            RESULT_TEXT.get(i["result"], i["result"]), (checker or {}).get("real_name", ""), i["remark"] or "",
        ])
    content = build_xlsx("盘点明细", headers, data, [18, 24, 18, 18, 12, 12, 24])
    return xlsx_response(content, "inventory.xlsx")
