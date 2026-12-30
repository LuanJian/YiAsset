"""看板统计（部门资产管理员按分管部门过滤）。"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.clock import days_ago_str, datetime_days_ago_str, today_str
from app.core.deps import get_db, require_perm
from app.core.respond import ok
from app.core.sql import all_rows, one_row, scalar
from app.services.helpers import scope_dept_cond

router = APIRouter()


@router.get("/stats")
def stats(user: dict = Depends(require_perm("dashboard:view")), db: Session = Depends(get_db)):
    scope = scope_dept_cond(user, "a.dept_id")
    where, params = ("", [])
    if scope:
        where, params = (f"WHERE {scope[0]}", list(scope[1]))
    and_scope, sp = ("", [])
    if scope:
        and_scope, sp = (f" AND {scope[0]}", list(scope[1]))

    status_count = {
        r["status"]: r["c"]
        for r in all_rows(db, f"SELECT a.status, COUNT(*) AS c FROM asset a {where} GROUP BY a.status", *params)
    }
    total = scalar(db, f"SELECT COUNT(*) AS c FROM asset a {where}", *params)
    total_value = scalar(
        db, f"SELECT COALESCE(SUM(a.price), 0) AS v FROM asset a WHERE a.status != 'scrapped'{and_scope}", *sp
    )

    cat_rows = all_rows(
        db,
        f"""SELECT c.name, COUNT(*) AS c FROM asset a JOIN asset_category c ON a.category_id = c.id
           WHERE a.status != 'scrapped'{and_scope} GROUP BY c.name ORDER BY c DESC LIMIT 8""",
        *sp,
    )

    # 近 7 天申请趋势
    trend = []
    today = date.today()
    for i in range(6, -1, -1):
        day = (today - timedelta(days=i)).isoformat()
        row = {"date": day[5:]}
        for key, table in (("borrow", "asset_borrow"), ("transfer", "asset_transfer"),
                           ("repair", "repair_order"), ("return", "return_request")):
            row[key] = one_row(
                db,
                f"""SELECT COUNT(*) AS c FROM {table} o JOIN asset a ON o.asset_id = a.id
                    WHERE o.created_at LIKE ?{and_scope}""",
                day + "%", *sp,
            )["c"]
        trend.append(row)

    def count(sql: str, *extra) -> int:
        return one_row(db, sql, *extra)["c"]

    def asset_count(table: str, cond: str) -> int:
        return count(
            f"SELECT COUNT(*) AS c FROM {table} o JOIN asset a ON o.asset_id = a.id WHERE {cond}{and_scope}", *sp
        )

    dept_scope = scope_dept_cond(user, "o.dept_id")
    dept_where, dp = ("", [])
    if dept_scope:
        dept_where, dp = (f" AND {dept_scope[0]}", list(dept_scope[1]))

    todos = {
        "borrow_pending": asset_count("asset_borrow", "o.status = 'pending'"),
        "borrow_issuing": asset_count("asset_borrow", "o.status = 'approved'"),
        "transfer_pending": asset_count("asset_transfer", "o.status = 'pending'"),
        "repair_pending": asset_count("repair_order", "o.status = 'pending'"),
        "repair_doing": asset_count("repair_order", "o.status = 'repairing'"),
        "return_pending": asset_count("return_request", "o.status = 'pending'"),
        "scrap_pending": asset_count("scrap_record", "o.approve_status = 'pending'"),
        "purchase_pending": count(
            f"SELECT COUNT(*) AS c FROM purchase_order o WHERE o.status = 'pending'{dept_where}", *dp
        ),
        "borrow_dept_pending": asset_count(
            "asset_borrow", "o.status = 'pending' AND o.current_stage = 'dept'"
        ),
        "transfer_dept_pending": asset_count(
            "asset_transfer", "o.status = 'pending' AND o.current_stage = 'dept'"
        ),
        "consumable_alarm": count(
            "SELECT COUNT(*) AS c FROM consumable WHERE status = 1 AND stock <= warn_stock"
        ),
        "inventory_doing": count(
            f"""SELECT COUNT(*) AS c FROM inventory_task t WHERE t.status = 'in_progress'
                {("AND EXISTS (SELECT 1 FROM inventory_item i JOIN asset a ON i.asset_id = a.id WHERE i.task_id = t.id AND " + scope[0] + ")") if scope else ""}""",
            *sp,
        ),
    }

    user_where, up = ("", [])
    if scope:
        user_where, up = (" AND " + scope[0].replace("a.dept_id", "dept_id"), list(scope[1]))

    return ok({
        "total": total,
        "total_value": total_value,
        "status_count": status_count,
        "category_dist": cat_rows,
        "trend": trend,
        "todos": todos,
        "idle_count": count(
            f"""SELECT COUNT(*) AS c FROM asset a WHERE a.status = 'in_stock'
               AND COALESCE(a.updated_at, a.created_at) <= ?{and_scope}""",
            datetime_days_ago_str(90), *sp,
        ),
        "warranty_expiring": count(
            f"""SELECT COUNT(*) AS c FROM asset a WHERE a.warranty_until IS NOT NULL AND a.status != 'scrapped'
               AND a.warranty_until >= ? AND a.warranty_until <= ?{and_scope}""",
            today_str(), (today + timedelta(days=30)).isoformat(), *sp,
        ),
        "user_count": count(f"SELECT COUNT(*) AS c FROM sys_user WHERE status = 1{user_where}", *up),
        "dept_count": (
            count(
                "SELECT COUNT(*) AS c FROM sys_dept WHERE id IN (" + ",".join("?" * len(scope[1])) + ")",
                *scope[1],
            ) if scope else count("SELECT COUNT(*) AS c FROM sys_dept")
        ),
        "log_today": count("SELECT COUNT(*) AS c FROM sys_log WHERE created_at >= ?", days_ago_str(0)),
    })
