"""开放接口：供 YiDesk 工单详情读取资产财务信息（X-API-Key 鉴权）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_scope
from app.core.sql import one_row
from app.services.depreciation import calc_depreciation
from app.services.helpers import add_flow
from app.services.status import ASSET_STATUS_TEXT

router = APIRouter()


@router.get("/assets/{asset_no}")
def open_asset(
    asset_no: str,
    request: Request,
    key: dict = Depends(require_scope("asset:read")),
    db: Session = Depends(get_db),
):
    """资产财务信息只读接口（打通规范 §4.2，供 YiDesk 工单详情消费）。"""
    a = one_row(
        db,
        """SELECT a.*, c.name AS category_name, d.name AS dept_name,
           ar.name AS area_name, u.real_name AS owner_name,
           (SELECT MAX(s.scrap_date) FROM scrap_record s WHERE s.asset_id = a.id) AS _scrap_date
           FROM asset a
           LEFT JOIN asset_category c ON a.category_id = c.id
           LEFT JOIN sys_dept d ON a.dept_id = d.id
           LEFT JOIN storage_area ar ON a.area_id = ar.id
           LEFT JOIN sys_user u ON a.owner_user_id = u.id
           WHERE a.asset_no = ?""",
        asset_no.strip().upper(),
    )
    if not a:
        return JSONResponse({"error": "资产不存在"}, status_code=404)
    dep = calc_depreciation(a, a.get("_scrap_date"))
    # 留痕：服务间访问记录（不含任何密钥信息）
    add_flow(db, a["id"], "信息查询", f"开放接口被查询（来源 API Key：{key['name']}）", None)
    return {
        "asset_no": a["asset_no"],
        "name": a["name"],
        "category_name": a["category_name"],
        "brand": a["brand"],
        "model_spec": a["model_spec"],
        "sn": a["sn"],
        "status": a["status"],
        "status_label": ASSET_STATUS_TEXT.get(a["status"], a["status"]),
        "purchase_date": a["purchase_date"],
        "price": a["price"],
        "supplier": a["supplier"],
        "warranty_until": a["warranty_until"],
        "dept_name": a["dept_name"],
        "area_name": a["area_name"],
        "owner_name": a["owner_name"],
        "depreciation": dep,
    }
