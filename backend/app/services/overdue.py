"""定时检查：借用逾期、归还到期预提醒、保修临期提醒（启动即查一次，之后每 6 小时一次）。"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.core.clock import days_from_today, diff_days, parse_date, today_str
from app.core.sql import all_rows, run
from app.services.helpers import notify_role, notify_user


def check_overdue_borrows(db: Session) -> int:
    """扫描逾期未归还的借用单并发送提醒（overdue_notified 防重，每单只提醒一次）。"""
    rows = all_rows(
        db,
        """SELECT o.*, a.name AS asset_name, a.asset_no, u.real_name AS applicant_name
           FROM asset_borrow o
           JOIN asset a ON o.asset_id = a.id
           JOIN sys_user u ON o.applicant_id = u.id
           WHERE o.status = 'issued' AND o.expect_return_date IS NOT NULL
             AND o.expect_return_date < ? AND o.overdue_notified = 0""",
        today_str(),
    )
    count = 0
    for o in rows:
        expect = parse_date(o["expect_return_date"])
        days = max(1, diff_days(date.today(), expect)) if expect else 1
        try:
            notify_user(
                db, o["applicant_id"], "资产归还逾期提醒",
                f"您领用的资产「{o['asset_name']}」（{o['asset_no']}）预计归还日期为 {o['expect_return_date']}，已逾期 {days} 天，请尽快办理归还。",
                "approval", "borrow", o["id"],
            )
            notify_role(
                db, "asset_admin", "资产归还逾期跟进",
                f"{o['applicant_name']} 领用的资产「{o['asset_name']}」（{o['asset_no']}，单号 {o['apply_no']}）已逾期 {days} 天未归还，请跟进。",
                "approval", "borrow", o["id"],
            )
            run(db, "UPDATE asset_borrow SET overdue_notified = 1 WHERE id = ?", o["id"])
            count += 1
        except Exception:  # noqa: BLE001  单条失败不影响其余提醒
            pass
    return count


def check_upcoming_returns(db: Session) -> int:
    """归还到期预提醒：预计归还日期在今后 3 天内且尚未提醒。"""
    rows = all_rows(
        db,
        """SELECT o.*, a.name AS asset_name, a.asset_no
           FROM asset_borrow o JOIN asset a ON o.asset_id = a.id
           WHERE o.status = 'issued' AND o.expect_return_date IS NOT NULL
             AND o.expect_return_date >= ? AND o.expect_return_date <= ?
             AND o.pre_notified = 0""",
        today_str(), days_from_today(3),
    )
    count = 0
    for o in rows:
        try:
            notify_user(
                db, o["applicant_id"], "资产归还到期提醒",
                f"您领用的资产「{o['asset_name']}」（{o['asset_no']}）将于 {o['expect_return_date']} 到期，请提前安排归还。",
                "approval", "borrow", o["id"],
            )
            run(db, "UPDATE asset_borrow SET pre_notified = 1 WHERE id = ?", o["id"])
            count += 1
        except Exception:  # noqa: BLE001
            pass
    return count


def check_warranty_expiry(db: Session) -> int:
    """保修临期提醒：保修截止日在今后 30 天内且尚未提醒（每资产提醒一次）。"""
    rows = all_rows(
        db,
        """SELECT a.*, u.real_name AS owner_name FROM asset a
           LEFT JOIN sys_user u ON a.owner_user_id = u.id
           WHERE a.warranty_until IS NOT NULL AND a.status != 'scrapped' AND a.warranty_notified = 0
             AND a.warranty_until >= ? AND a.warranty_until <= ?""",
        today_str(), days_from_today(30),
    )
    count = 0
    for a in rows:
        try:
            owner = f"（使用人：{a['owner_name']}）" if a.get("owner_name") else ""
            detail = f"资产「{a['name']}」（{a['asset_no']}）保修将于 {a['warranty_until']} 到期{owner}，请及时安排检修或续保。"
            notify_role(db, "asset_admin", "资产保修临期提醒", detail, "system", "asset", a["id"])
            if a.get("owner_user_id"):
                notify_user(db, a["owner_user_id"], "您的资产保修即将到期", detail, "system", "asset", a["id"])
            run(db, "UPDATE asset SET warranty_notified = 1 WHERE id = ?", a["id"])
            count += 1
        except Exception:  # noqa: BLE001
            pass
    return count


def run_all(db: Session) -> tuple[int, int, int]:
    return check_overdue_borrows(db), check_upcoming_returns(db), check_warranty_expiry(db)
