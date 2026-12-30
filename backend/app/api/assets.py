"""资产台账：列表、详情、新增、编辑、删除、导入导出、二维码标签、附件。"""

from __future__ import annotations

import base64
import io
import os
import secrets
import time

import qrcode
from fastapi import APIRouter, Body, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from app.core.clock import now_str, today_str
from app.core.config import UPLOADS_DIR, get_config
from app.core.deps import get_db, require_perm
from app.core.respond import BizError, ok, page_of, page_resp, path_id, to_number
from app.core.sql import all_rows, insert, one_row, run
from app.services.depreciation import calc_depreciation
from app.services.excel import build_xlsx, read_xlsx_rows, xlsx_response
from app.services.filetype import ATTACHMENT_TYPES, detect_upload
from app.services.helpers import add_flow, assert_in_scope, gen_asset_no, scope_dept_cond
from app.services.status import ASSET_STATUS_TEXT

router = APIRouter()

ATTACH_DIR = UPLOADS_DIR / "attachments"

EXPORT_HEADERS = ["资产编号", "名称", "分类", "品牌", "型号", "序列号", "采购日期", "单价(元)", "供应商", "状态", "使用人", "部门", "存放区域", "备注"]


def _scrapped_at_map(db: Session, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = all_rows(
        db,
        f"SELECT asset_id, MAX(scrap_date) AS d FROM scrap_record WHERE asset_id IN ({placeholders}) GROUP BY asset_id",
        *ids,
    )
    return {r["asset_id"]: r["d"] for r in rows}


def _with_depreciation(db: Session, rows: list[dict]) -> list[dict]:
    today = today_str()
    scrap_map = _scrapped_at_map(db, [r["id"] for r in rows])
    for r in rows:
        r["depreciation"] = calc_depreciation(r, scrap_map.get(r["id"]), today)
    return rows


def _build_filter(q, user: dict) -> tuple[str, list]:
    conds: list[str] = []
    params: list = []
    if q.get("keyword"):
        conds.append("(a.name LIKE ? OR a.asset_no LIKE ? OR a.brand LIKE ? OR a.model_spec LIKE ? OR a.sn LIKE ?)")
        params.extend([f"%{q.get('keyword')}%"] * 5)
    if q.get("status"):
        conds.append("a.status = ?")
        params.append(q.get("status"))
    if q.get("category_id"):
        conds.append("a.category_id = ?")
        params.append(q.get("category_id"))
    if q.get("area_id"):
        conds.append("a.area_id = ?")
        params.append(q.get("area_id"))
    if q.get("dept_id"):
        conds.append("a.dept_id = ?")
        params.append(q.get("dept_id"))
    scope = scope_dept_cond(user, "a.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    return ("WHERE " + " AND ".join(conds) if conds else ""), params


def _read_upload(file: UploadFile, max_bytes: int) -> bytes:
    data = file.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise BizError("文件大小超过限制")
    return data


@router.get("")
def list_assets(request: Request, user: dict = Depends(require_perm("asset:view")), db: Session = Depends(get_db)):
    where, params = _build_filter(request.query_params, user)
    _page, size, offset = page_of(request, 30)
    total = one_row(db, f"SELECT COUNT(*) AS c FROM asset a {where}", *params)["c"]
    rows = all_rows(
        db,
        f"""SELECT a.*, c.name AS category_name, ar.name AS area_name, d.name AS dept_name, u.real_name AS owner_name
           FROM asset a
           LEFT JOIN asset_category c ON a.category_id = c.id
           LEFT JOIN storage_area ar ON a.area_id = ar.id
           LEFT JOIN sys_dept d ON a.dept_id = d.id
           LEFT JOIN sys_user u ON a.owner_user_id = u.id
           {where} ORDER BY a.id DESC LIMIT ? OFFSET ?""",
        *params, size, offset,
    )
    return page_resp(_with_depreciation(db, rows), total)


@router.get("/options")
def asset_options(request: Request, user: dict = Depends(require_perm("asset:view")), db: Session = Depends(get_db)):
    status = request.query_params.get("status")
    conds: list[str] = []
    params: list = []
    if status:
        conds.append("a.status = ?")
        params.append(status)
    scope = scope_dept_cond(user, "a.dept_id")
    if scope:
        conds.append(scope[0])
        params.extend(scope[1])
    where = "WHERE " + " AND ".join(conds) if conds else ""
    rows = all_rows(
        db,
        f"""SELECT a.id, a.asset_no, a.name, a.status, u.real_name AS owner_name
           FROM asset a LEFT JOIN sys_user u ON a.owner_user_id = u.id {where} ORDER BY a.asset_no""",
        *params,
    )
    return ok(rows)


@router.get("/import-template")
def import_template(user: dict = Depends(require_perm("asset:io"))):
    sample = ["", "（必填）示例：ThinkPad T14 笔记本", "（必填）须与系统中分类名称一致，如：笔记本电脑", "联想", "T14 Gen3", "",
              "2025-06-15", "6999", "", "", "", "", "（建议填写）中心仓库", ""]
    content = build_xlsx("资产导入", EXPORT_HEADERS, [sample], [16] * len(EXPORT_HEADERS))
    return xlsx_response(content, "asset-import-template.xlsx")


@router.get("/export")
def export_assets(request: Request, user: dict = Depends(require_perm("asset:io")), db: Session = Depends(get_db)):
    where, params = _build_filter(request.query_params, user)
    rows = all_rows(
        db,
        f"""SELECT a.*, c.name AS category_name, ar.name AS area_name, d.name AS dept_name, u.real_name AS owner_name
           FROM asset a
           LEFT JOIN asset_category c ON a.category_id = c.id
           LEFT JOIN storage_area ar ON a.area_id = ar.id
           LEFT JOIN sys_dept d ON a.dept_id = d.id
           LEFT JOIN sys_user u ON a.owner_user_id = u.id
           {where} ORDER BY a.asset_no""",
        *params,
    )
    data = [
        [
            a["asset_no"], a["name"], a["category_name"], a["brand"] or "", a["model_spec"] or "", a["sn"] or "",
            a["purchase_date"] or "", a["price"] if a["price"] is not None else "", a["supplier"] or "",
            ASSET_STATUS_TEXT.get(a["status"], a["status"]), a["owner_name"] or "", a["dept_name"] or "",
            a["area_name"] or "", a["remark"] or "",
        ]
        for a in rows
    ]
    content = build_xlsx("资产台账", EXPORT_HEADERS, data, [16] * len(EXPORT_HEADERS))
    return xlsx_response(content, "assets.xlsx")


@router.post("/import")
def import_assets(
    file: UploadFile | None = File(default=None),
    user: dict = Depends(require_perm("asset:io")),
    db: Session = Depends(get_db),
):
    if not file:
        raise BizError("请上传 Excel 文件（.xlsx）")
    rows = read_xlsx_rows(_read_upload(file, 5 * 1024 * 1024), 2000)
    cats = all_rows(db, "SELECT * FROM asset_category")
    cat_by_name = {c["name"]: {"id": c["id"], "code": c["code"]} for c in cats}
    areas = all_rows(db, "SELECT * FROM storage_area")
    area_by_name = {a["name"]: a["id"] for a in areas}
    errors: list[str] = []
    success = 0
    for idx, row in enumerate(rows):
        row_no = idx + 2
        cell = lambda k: row[k - 1] if k - 1 < len(row) else ""  # noqa: E731
        name = cell(2)
        cat_name = cell(3)
        if not name and not cat_name:
            continue
        if not name or not cat_name:
            errors.append(f"第 {row_no} 行：名称与分类为必填")
            continue
        if cat_name not in cat_by_name:
            errors.append(f"第 {row_no} 行：分类「{cat_name}」在系统中不存在")
            continue
        area_name = cell(13)
        area_id = area_by_name.get(area_name) or area_by_name.get("中心仓库")
        price_raw = cell(8)
        price = (to_number(price_raw) or None) if price_raw else None
        try:
            with db.begin_nested():
                no = gen_asset_no(db, cat_by_name[cat_name]["code"], cat_by_name[cat_name]["id"])
                now = now_str()
                aid = insert(
                    db,
                    """INSERT INTO asset (asset_no, name, category_id, brand, model_spec, sn, purchase_date, price, supplier,
                       status, area_id, remark, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,'in_stock',?,?,?,?)""",
                    no, name, cat_by_name[cat_name]["id"], cell(4) or None, cell(5) or None, cell(6) or None,
                    cell(7) or None, price, cell(9) or None, area_id, cell(14) or None, now, now,
                )
                add_flow(db, aid, "入库", "Excel 导入入库", user)
            success += 1
        except Exception as exc:  # noqa: BLE001
            errors.append(f"第 {row_no} 行：写入失败（{exc}）")
    return ok({"success": success, "errors": errors})


@router.get("/qrcode")
def qrcode_labels(request: Request, user: dict = Depends(require_perm("asset:tag")), db: Session = Depends(get_db)):
    ids = [int(x) for x in str(request.query_params.get("ids") or "").split(",") if x.strip().isdigit() and int(x) > 0]
    if not ids:
        raise BizError("请选择资产")
    placeholders = ",".join("?" * len(ids))
    params: list = list(ids)
    scope = scope_dept_cond(user, "a.dept_id")
    extra = ""
    if scope:
        extra = f" AND {scope[0]}"
        params.extend(scope[1])
    rows = all_rows(
        db,
        f"""SELECT a.id, a.asset_no, a.name, a.brand, a.model_spec, ar.name AS area_name
           FROM asset a LEFT JOIN storage_area ar ON a.area_id = ar.id
           WHERE a.id IN ({placeholders}){extra}""",
        *params,
    )
    out = []
    for row in rows:
        qr = qrcode.QRCode(border=1, box_size=10)
        qr.add_data(row["asset_no"])
        qr.make(fit=True)
        img = qr.make_image().get_image().convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        row = dict(row)
        row["qr"] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        out.append(row)
    return ok(out)


@router.post("")
def create_asset(
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("asset:create")),
    db: Session = Depends(get_db),
):
    b = payload
    if not b.get("name") or not b.get("category_id"):
        raise BizError("名称与分类必填")
    if b.get("price") not in (None, ""):
        p = to_number(b.get("price"))
        if p is None or p < 0 or p > 1e9:
            raise BizError("单价必须为 0 到 10 亿之间的数字")
    cat = one_row(db, "SELECT id, code FROM asset_category WHERE id = ?", b.get("category_id"))
    if not cat:
        raise BizError("分类不存在")
    if b.get("area_id"):
        if not one_row(db, "SELECT id FROM storage_area WHERE id = ?", b.get("area_id")):
            raise BizError("存放区域不存在")
    no = gen_asset_no(db, cat["code"], cat["id"])
    now = now_str()
    raw_rate = b.get("residual_rate")
    residual_rate = None if raw_rate is None else to_number(raw_rate)
    raw_years = b.get("depreciation_years")
    aid = insert(
        db,
        """INSERT INTO asset (asset_no, name, category_id, brand, model_spec, sn, purchase_date, price, supplier,
           status, area_id, remark, depreciation_years, residual_rate, depreciation_start, warranty_until, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,'in_stock',?,?,?,?,?,?,?,?)""",
        no, b.get("name"), b.get("category_id"), b.get("brand") or None, b.get("model_spec") or None, b.get("sn") or None,
        b.get("purchase_date") or None, to_number(b.get("price")) if b.get("price") else None,
        b.get("supplier") or None, b.get("area_id") or None, b.get("remark") or None,
        to_number(raw_years) if raw_years else None, residual_rate,
        b.get("depreciation_start") or b.get("purchase_date") or None, b.get("warranty_until") or None, now, now,
    )
    add_flow(db, aid, "入库", "新增资产入库", user)
    return ok({"asset_no": no})


@router.get("/{asset_id}")
def asset_detail(asset_id: str, user: dict = Depends(require_perm("asset:view")), db: Session = Depends(get_db)):
    a = one_row(
        db,
        """SELECT a.*, c.name AS category_name, ar.name AS area_name, d.name AS dept_name, u.real_name AS owner_name
           FROM asset a
           LEFT JOIN asset_category c ON a.category_id = c.id
           LEFT JOIN storage_area ar ON a.area_id = ar.id
           LEFT JOIN sys_dept d ON a.dept_id = d.id
           LEFT JOIN sys_user u ON a.owner_user_id = u.id
           WHERE a.id = ?""",
        path_id(asset_id),
    )
    if not a:
        raise BizError("资产不存在")
    assert_in_scope(db, user, a["dept_id"])
    a["flows"] = all_rows(db, "SELECT * FROM asset_flow WHERE asset_id = ? ORDER BY id DESC LIMIT 50", a["id"])
    _with_depreciation(db, [a])
    return ok(a)


def _coalesce(payload: dict, key: str, existing):
    v = payload.get(key, existing)
    return existing if v is None else v


@router.put("/{asset_id}")
def update_asset(
    asset_id: str,
    payload: dict = Body(default={}),
    user: dict = Depends(require_perm("asset:update")),
    db: Session = Depends(get_db),
):
    a = one_row(db, "SELECT * FROM asset WHERE id = ?", path_id(asset_id))
    if not a:
        raise BizError("资产不存在")
    assert_in_scope(db, user, a["dept_id"])
    b = payload
    if b.get("category_id"):
        if not one_row(db, "SELECT id FROM asset_category WHERE id = ?", b.get("category_id")):
            raise BizError("分类不存在")
    if b.get("price") not in (None, ""):
        p = to_number(b.get("price"))
        if p is None or p < 0 or p > 1e9:
            raise BizError("单价必须为 0 到 10 亿之间的数字")

    if "price" in b:
        p = to_number(b.get("price"))
        price = p if p else None
    else:
        price = a["price"]
    if "depreciation_years" in b:
        v = to_number(b.get("depreciation_years"))
        dep_years = v if v else None
    else:
        dep_years = a["depreciation_years"]
    if "residual_rate" in b:
        residual_rate = None if b.get("residual_rate") is None else to_number(b.get("residual_rate"))
    else:
        residual_rate = a["residual_rate"]
    if "depreciation_start" in b:
        dep_start = b.get("depreciation_start") or None
    else:
        dep_start = a["depreciation_start"]
    if "warranty_until" in b:
        warranty_until = b.get("warranty_until") or None
    else:
        warranty_until = a["warranty_until"]
    warranty_notified = a["warranty_notified"]
    if "warranty_until" in b and b.get("warranty_until") != a["warranty_until"]:
        warranty_notified = 0
    run(
        db,
        """UPDATE asset SET name = ?, category_id = ?, brand = ?, model_spec = ?, sn = ?, purchase_date = ?,
           price = ?, supplier = ?, remark = ?, depreciation_years = ?, residual_rate = ?, depreciation_start = ?,
           warranty_until = ?, warranty_notified = ?, updated_at = ? WHERE id = ?""",
        b.get("name") or a["name"], b.get("category_id") or a["category_id"],
        _coalesce(b, "brand", a["brand"]), _coalesce(b, "model_spec", a["model_spec"]),
        _coalesce(b, "sn", a["sn"]), _coalesce(b, "purchase_date", a["purchase_date"]),
        price, _coalesce(b, "supplier", a["supplier"]), _coalesce(b, "remark", a["remark"]),
        dep_years, residual_rate, dep_start, warranty_until, warranty_notified, now_str(), a["id"],
    )
    changes = []
    if b.get("name") and b["name"] != a["name"]:
        changes.append(f"名称 {a['name']} → {b['name']}")
    if "remark" in b and b.get("remark") != a["remark"]:
        changes.append("备注已修改")
    if changes:
        add_flow(db, a["id"], "信息变更", "；".join(changes), user)
    return ok()


@router.get("/{asset_id}/attachments")
def list_attachments(asset_id: str, user: dict = Depends(require_perm("asset:view")), db: Session = Depends(get_db)):
    asset = one_row(db, "SELECT id, dept_id FROM asset WHERE id = ?", path_id(asset_id))
    if not asset:
        raise BizError("资产不存在")
    assert_in_scope(db, user, asset["dept_id"])
    rows = all_rows(
        db,
        """SELECT t.*, u.real_name AS uploader_name FROM asset_attachment t
           LEFT JOIN sys_user u ON t.uploader_id = u.id WHERE t.asset_id = ? ORDER BY t.id DESC""",
        asset["id"],
    )
    return ok(rows)


@router.post("/{asset_id}/attachments")
def upload_attachment(
    asset_id: str,
    file: UploadFile | None = File(default=None),
    user: dict = Depends(require_perm("asset:update")),
    db: Session = Depends(get_db),
):
    asset = one_row(db, "SELECT id, dept_id FROM asset WHERE id = ?", path_id(asset_id))
    if not asset:
        raise BizError("资产不存在")
    assert_in_scope(db, user, asset["dept_id"])
    if not file:
        raise BizError("请选择文件")
    limit = get_config().upload_max_mb * 1024 * 1024
    data = _read_upload(file, limit)
    ext, mime = detect_upload(file.filename, data, ATTACHMENT_TYPES, "图片 / PDF / Word / Excel / Zip 附件")
    ATTACH_DIR.mkdir(parents=True, exist_ok=True)
    fname = f"{int(time.time() * 1000)}-{secrets.token_hex(12)}.{ext}"
    (ATTACH_DIR / fname).write_bytes(data)
    now = now_str()
    att_id = insert(
        db,
        """INSERT INTO asset_attachment (asset_id, file_name, file_path, file_size, mime, uploader_id, created_at)
           VALUES (?,?,?,?,?,?,?)""",
        asset["id"], file.filename or fname, f"/uploads/attachments/{fname}", len(data), mime, user["id"], now,
    )
    return ok({"id": att_id})


@router.delete("/attachments/{att_id}")
def delete_attachment(att_id: str, user: dict = Depends(require_perm("asset:update")), db: Session = Depends(get_db)):
    t = one_row(
        db,
        """SELECT t.*, a.dept_id FROM asset_attachment t
           JOIN asset a ON t.asset_id = a.id WHERE t.id = ?""",
        path_id(att_id),
    )
    if not t:
        raise BizError("附件不存在")
    assert_in_scope(db, user, t["dept_id"])
    # 只按文件名删除附件目录内的文件，避免历史脏数据中的 ../ 路径越界删除
    fname = os.path.basename(str(t["file_path"] or ""))
    if fname:
        try:
            target = (ATTACH_DIR / fname).resolve()
            if target.is_relative_to(ATTACH_DIR.resolve()) and target.is_file():
                target.unlink()
        except OSError:
            pass
    run(db, "DELETE FROM asset_attachment WHERE id = ?", t["id"])
    return ok()


@router.delete("/{asset_id}")
def delete_asset(asset_id: str, user: dict = Depends(require_perm("asset:delete")), db: Session = Depends(get_db)):
    a = one_row(db, "SELECT * FROM asset WHERE id = ?", path_id(asset_id))
    if not a:
        raise BizError("资产不存在")
    assert_in_scope(db, user, a["dept_id"])
    if a["status"] == "in_use":
        raise BizError("资产在用中，请先办理归还")
    if a["status"] == "repair":
        raise BizError("资产维修中，请先完成维修工单")
    if a["status"] == "return_pending":
        raise BizError("资产存在待验收的归还申请")
    if one_row(db, "SELECT id FROM asset_borrow WHERE asset_id = ? AND status IN ('pending','approved') LIMIT 1", a["id"]):
        raise BizError("资产存在进行中的领用申请")
    # 级联清理：附件记录与磁盘文件
    for t in all_rows(db, "SELECT file_path FROM asset_attachment WHERE asset_id = ?", a["id"]):
        fname = os.path.basename(str(t["file_path"] or ""))
        if fname:
            try:
                target = (ATTACH_DIR / fname).resolve()
                if target.is_relative_to(ATTACH_DIR.resolve()) and target.is_file():
                    target.unlink()
            except OSError:
                pass
    run(db, "DELETE FROM asset_attachment WHERE asset_id = ?", a["id"])
    run(db, "DELETE FROM asset WHERE id = ?", a["id"])
    run(db, "DELETE FROM asset_flow WHERE asset_id = ?", a["id"])
    return ok()
