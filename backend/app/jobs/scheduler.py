"""后台定时任务：逾期/到期/保修提醒（6h）、自动备份（24h）、YiDesk outbox 重试（60s）。

使用线程池型 BackgroundScheduler（任务内是同步阻塞 IO，避免阻塞事件循环）；
启动即各跑一次，与原 Node 版行为一致。
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.models.database import create_session

logger = logging.getLogger("jobs")

scheduler = BackgroundScheduler(timezone="Asia/Shanghai")


def _overdue_job() -> None:
    from app.services import overdue

    db = create_session()
    try:
        o, u, w = overdue.run_all(db)
        db.commit()
        if o or u or w:
            logger.info("提醒扫描：逾期 %s / 到期预提醒 %s / 保修临期 %s", o, u, w)
    finally:
        db.close()


def _backup_job() -> None:
    from app.services.backup import create_backup

    try:
        path = create_backup()
        logger.info("自动备份完成：%s", path)
    except Exception:  # noqa: BLE001
        logger.exception("自动备份失败")


def _outbox_job() -> None:
    from app.services import yidesk

    db = create_session()
    try:
        n = yidesk.process_pending(db)
        db.commit()
        if n:
            logger.info("YiDesk outbox 处理 %s 条", n)
    except Exception:  # noqa: BLE001
        logger.exception("YiDesk outbox 扫描失败")
    finally:
        db.close()


def _guarded(name: str, func) -> None:
    try:
        func()
    except Exception:  # noqa: BLE001
        logger.exception("定时任务 %s 失败", name)


def start() -> None:
    scheduler.add_job(_guarded, "interval", hours=6, args=["overdue", _overdue_job], id="overdue",
                      max_instances=1, coalesce=True)
    scheduler.add_job(_guarded, "interval", hours=24, args=["backup", _backup_job], id="backup",
                      max_instances=1, coalesce=True)
    scheduler.add_job(_guarded, "interval", seconds=60, args=["outbox", _outbox_job], id="outbox",
                      max_instances=1, coalesce=True)
    scheduler.start()
    _guarded("overdue", _overdue_job)
    _guarded("backup", _backup_job)
    _guarded("outbox", _outbox_job)


def shutdown() -> None:
    try:
        scheduler.shutdown(wait=False)
    except Exception:  # noqa: BLE001
        pass
