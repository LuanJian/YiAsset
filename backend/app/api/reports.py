"""报表中心：部门统计、增长趋势、折旧趋势、维修费用、闲置资产、保修临期。"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import datetime_days_ago_str, diff_days, parse_date
from app.core.deps import get_db, require_perm
from app.core.respond import ok, parse_int, round2
from app.core.sql import all_rows, one_row
from app.services.depreciation import accumulated_at_month
from app.services.excel import build_xlsx, xlsx_response
from app.services.helpers import scope_dept_cond
from app.services.status import ASSET_STATUSES, ASSET_STATUS_TEXT

router = APIRouter()

STATUSES = ASSET_STATUSES


def _last_months(n: int) -> list[dict]:
    out = []
    today = date.today()
    y, m = today.year, today.month
    for i in range(n - 1, -1, -1):
        mm = m - i
        yy = y
        while mm <= 0:
            mm += 12
            yy -= 1
        out.append({"y": yy, "m": mm, "key": f"{yy}-{mm:02d}"})
    return out


def _month_end(key: str) -> str:
    y, m = (int(x) for x in key.split("-"))
    nxt = date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1)
    return (date.fromordinal(nxt.toordinal() - 1)).isoformat()


@router.get("/dept-stats")
def dept_stats(user: dict = Depends(require_perm("dashboard:view")), db: Session = Depends(get_db)):
    """部门资产统计：部门 × 状态数量 + 价值。"""
    scope = scope_dept_cond(user, "a.dept_id")
    where, params = ("", [])
    if scope:
        where, params = (f"WHERE {scope[0]}", list(scope[1]))
    rows = all_rows(
        db,
        f"""SELECT COALESCE(d.name, '未分配') AS dept, a.status, COUNT(*) AS cnt, COALESCE(SUM(a.price), 0) AS value
           FROM asset a LEFT JOIN sys_dept d ON a.dept_id = d.id
           {where} GROUP BY d.name, a.status ORDER BY d.name""",
        *params,
    )
    grouped: dict[str, dict] = {}
    for row in rows:
        dept = grouped.setdefault(row["dept"], {"dept": row["dept"], "total": 0, "value": 0, "by_status": {}})
        dept["by_status"][row["status"]] = row["cnt"]
        dept["total"] += row["cnt"]
        if row["status"] != "scrapped":
            dept["value"] = round2(dept["value"] + row["value"])
    return ok({"statuses": STATUSES, "list": list(grouped.values())})


@router.get("/growth-trend")
def growth_trend(user: dict = Depends(require_perm("dashboard:view")), db: Session = Depends(get_db)):
    """资产增长趋势：近 12 个月入库数量与金额。"""
    months = _last_months(12)
    scope = scope_dept_cond(user, "a.dept_id")
    where, params = ("", [])
    if scope:
        where, params = (f"WHERE {scope[0]}", list(scope[1]))
    rows = all_rows(
        db,
        f"""SELECT COALESCE(substr(a.purchase_date, 1, 7), substr(a.created_at, 1, 7)) AS ym,
           COUNT(*) AS cnt, COALESCE(SUM(a.price), 0) AS value FROM asset a {where} GROUP BY ym""",
        *params,
    )
    by_month = {r["ym"]: r for r in rows}
    return ok([
        {"month": m["key"], "count": (by_month.get(m["key"]) or {}).get("cnt", 0),
         "value": (by_month.get(m["key"]) or {}).get("value", 0)}
        for m in months
    ])


@router.get("/depreciation-trend")
def depreciation_trend(user: dict = Depends(require_perm("dashboard:view")), db: Session = Depends(get_db)):
    """折旧趋势：近 12 个月每月末的原值 / 累计折旧 / 净值。"""
    months = _last_months(12)
    scope = scope_dept_cond(user, "a.dept_id")
    extra, params = ("", [])
    if scope:
        extra, params = (f" AND {scope[0]}", list(scope[1]))
    assets = all_rows(
        db,
        f"""SELECT a.*, (SELECT MAX(scrap_date) FROM scrap_record s WHERE s.asset_id = a.id) AS _scrapped_at
           FROM asset a WHERE a.price > 0{extra}""",
        *params,
    )
    out = []
    for m in months:
        end = _month_end(m["key"])
        price = 0.0
        dep = 0.0
        for a in assets:
            start = a["depreciation_start"] or a["purchase_date"] or str(a["created_at"] or "")[:10]
            if not start or start[:7] > m["key"]:
                continue
            price += float(a["price"] or 0)
            dep += accumulated_at_month(a, end)
        out.append({
            "month": m["key"],
            "price": round2(price),
            "accumulated": round2(dep),
            "net_value": round2(price - dep),
        })
    return ok(out)


@router.get("/repair-cost")
def repair_cost(user: dict = Depends(require_perm("dashboard:view")), db: Session = Depends(get_db)):
    """维修费用统计：TOP 资产 + 部门汇总。"""
    scope = scope_dept_cond(user, "a.dept_id")
    extra, params = ("", [])
    if scope:
        extra, params = (f" AND {scope[0]}", list(scope[1]))
    top_assets = all_rows(
        db,
        f"""SELECT a.asset_no, a.name, SUM(o.cost) AS total_cost, COUNT(*) AS times
           FROM repair_order o JOIN asset a ON o.asset_id = a.id
           WHERE o.status IN ('completed', 'scrapped') AND o.cost > 0{extra}
           GROUP BY a.id, a.asset_no, a.name ORDER BY total_cost DESC LIMIT 10""",
        *params,
    )
    by_dept = all_rows(
        db,
        f"""SELECT COALESCE(d.name, '未分配') AS dept, SUM(o.cost) AS total_cost, COUNT(*) AS times
           FROM repair_order o JOIN asset a ON o.asset_id = a.id
           LEFT JOIN sys_dept d ON a.dept_id = d.id
           WHERE o.status IN ('completed', 'scrapped'){extra}
           GROUP BY d.name ORDER BY total_cost DESC""",
        *params,
    )
    total = one_row(
        db,
        f"""SELECT COALESCE(SUM(o.cost), 0) AS v, COUNT(*) AS c
           FROM repair_order o JOIN asset a ON o.asset_id = a.id
           WHERE o.status IN ('completed','scrapped'){extra}""",
        *params,
    )
    return ok({"top_assets": top_assets, "by_dept": by_dept, "total_cost": total["v"], "total_orders": total["c"]})


@router.get("/idle-assets")
def idle_assets(request: Request, user: dict = Depends(require_perm("dashboard:view")), db: Session = Depends(get_db)):
    """闲置资产：在库超过阈值（默认 90 天）未投入使用的资产。"""
    idle_days = max(7, parse_int(request.query_params.get("days"), 90) or 90)
    scope = scope_dept_cond(user, "a.dept_id")
    extra, params = ("", [])
    if scope:
        extra, params = (f" AND {scope[0]}", list(scope[1]))
    rows = all_rows(
        db,
        f"""SELECT a.id, a.asset_no, a.name, a.price, a.updated_at, a.created_at,
           c.name AS category_name, d.name AS dept_name, ar.name AS area_name
           FROM asset a
           LEFT JOIN asset_category c ON a.category_id = c.id
           LEFT JOIN sys_dept d ON a.dept_id = d.id
           LEFT JOIN storage_area ar ON a.area_id = ar.id
           WHERE a.status = 'in_stock' AND COALESCE(a.updated_at, a.created_at) <= ?{extra}
           ORDER BY COALESCE(a.updated_at, a.created_at)""",
        datetime_days_ago_str(idle_days), *params,
    )
    today = date.today()
    for r in rows:
        d = parse_date(r["updated_at"] or r["created_at"])
        r["idle_days"] = diff_days(today, d) if d else 0
    rows.sort(key=lambda r: -r["idle_days"])
    return ok({
        "idle_days": idle_days,
        "total": len(rows),
        "total_value": round2(sum(float(x["price"] or 0) for x in rows)),
        "list": rows,
    })


@router.get("/warranty-expiring")
def warranty_expiring(user: dict = Depends(require_perm("dashboard:view")), db: Session = Depends(get_db)):
    """保修临期清单：30 天内到期 + 已过期（未报废）。"""
    from app.core.clock import days_from_today

    scope = scope_dept_cond(user, "a.dept_id")
    extra, params = ("", [])
    if scope:
        extra, params = (f" AND {scope[0]}", list(scope[1]))
    rows = all_rows(
        db,
        f"""SELECT a.id, a.asset_no, a.name, a.brand, a.model_spec, a.warranty_until,
           a.status, u.real_name AS owner_name, ar.name AS area_name, c.name AS category_name
           FROM asset a
           LEFT JOIN sys_user u ON a.owner_user_id = u.id
           LEFT JOIN storage_area ar ON a.area_id = ar.id
           LEFT JOIN asset_category c ON a.category_id = c.id
           WHERE a.warranty_until IS NOT NULL AND a.status != 'scrapped' AND a.warranty_until <= ?{extra}
           ORDER BY a.warranty_until""",
        days_from_today(30), *params,
    )
    today = date.today()
    for r in rows:
        d = parse_date(r["warranty_until"])
        r["days_left"] = diff_days(d, today) if d else 0
    return ok({
        "expiring_30d": sum(1 for r in rows if r["days_left"] >= 0),
        "expired": sum(1 for r in rows if r["days_left"] < 0),
        "list": rows,
    })


@router.get("/dept-stats/export")
def dept_stats_export(user: dict = Depends(require_perm("dashboard:view")), db: Session = Depends(get_db)):
    """部门统计导出。"""
    scope = scope_dept_cond(user, "a.dept_id")
    where, params = ("", [])
    if scope:
        where, params = (f"WHERE {scope[0]}", list(scope[1]))
    rows = all_rows(
        db,
        f"""SELECT COALESCE(d.name, '未分配') AS dept, a.status, COUNT(*) AS cnt, COALESCE(SUM(a.price), 0) AS value
           FROM asset a LEFT JOIN sys_dept d ON a.dept_id = d.id
           {where} GROUP BY d.name, a.status ORDER BY d.name""",
        *params,
    )
    status_text = ASSET_STATUS_TEXT
    grouped: dict[str, dict] = {}
    for row in rows:
        dept = grouped.setdefault(row["dept"], {"在库": 0, "在用": 0, "维修中": 0, "已报废": 0, "合计": 0, "资产总值": 0})
        dept[status_text.get(row["status"], row["status"])] = row["cnt"]
        dept["合计"] += row["cnt"]
        if row["status"] != "scrapped":
            dept["资产总值"] = round2(dept["资产总值"] + row["value"])
    headers = ["部门", "在库", "在用", "维修中", "已报废", "合计", "资产总值(元)"]
    data = [[dept, v["在库"], v["在用"], v["维修中"], v["已报废"], v["合计"], v["资产总值"]] for dept, v in grouped.items()]
    content = build_xlsx("部门资产统计", headers, data, [16, 10, 10, 10, 10, 10, 16])
    return xlsx_response(content, "dept-asset-stats.xlsx")
