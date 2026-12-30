"""YiDesk 对接：故障分类映射、开放建单、outbox 重试队列。"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

import httpx
from sqlalchemy.orm import Session

from app.core.clock import FMT_DT, now_str
from app.core.sql import all_rows, insert, run
from app.services.settings import get_settings

_CATEGORY_RULES = [
    (re.compile(r"卡纸|缺粉|硒鼓|打印机|复印|扫描"), "打印设备"),
    (re.compile(r"网络|掉线|IP|网线|断网|Wi-?Fi|无线"), "网络问题"),
    (re.compile(r"密码|账号|权限|锁定|域"), "账户相关"),
    (re.compile(r"蓝屏|崩溃|重装|系统|开机"), "系统安全"),
    (re.compile(r"安装|软件|授权|激活"), "软件安装"),
    (re.compile(r"投屏|投影|麦克|会议"), "会议设备"),
    (re.compile(r"屏|主板|硬盘|内存|电源|键盘|鼠标|噪音|异响|损坏|失灵|故障"), "硬件维修"),
]


def yidesk_config(db: Session) -> dict:
    cfg = get_settings(db)
    return {
        "base_url": (cfg.get("yidesk_base_url") or "").rstrip("/"),
        "api_key": cfg.get("yidesk_api_key") or "",
    }


def map_category(fault_desc: str | None) -> str:
    """AMS 故障 → YiDesk 工单分类（规范 §3.5，映射不到归「其他」）。"""
    d = str(fault_desc or "")
    for pattern, category in _CATEGORY_RULES:
        if pattern.search(d):
            return category
    return "其他"


def create_ticket_remote(db: Session, payload: dict) -> dict:
    """同步调用 YiDesk 建单（返回 {ok, ticket} 或 {ok: False, error}），8 秒超时。"""
    cfg = yidesk_config(db)
    if not cfg["base_url"] or not cfg["api_key"]:
        return {"ok": False, "error": "未配置 YiDesk 对接"}
    try:
        resp = httpx.post(
            f"{cfg['base_url']}/api/open/tickets",
            json=payload,
            headers={"Content-Type": "application/json", "X-API-Key": cfg["api_key"]},
            timeout=8.0,
            trust_env=False,
            follow_redirects=False,
        )
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"YiDesk 请求失败：{str(exc)[:200]}"}
    text_ = resp.text
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code >= 400 or body.get("code") == 1:
        detail = body.get("error") or body.get("msg") or text_
        return {"ok": False, "error": f"YiDesk 返回 {resp.status_code}：{str(detail)[:200]}"}
    return {"ok": True, "ticket": body.get("data") or body}


def enqueue_outbox(db: Session, kind: str, payload: dict) -> None:
    """入重试队列（失败不阻塞本地流程）。"""
    insert(
        db,
        """INSERT INTO outbox (kind, payload, status, attempts, next_retry_at, created_at)
           VALUES (?, ?, 'pending', 0, ?, ?)""",
        kind, json.dumps(payload, ensure_ascii=False), now_str(), now_str(),
    )


def process_one(db: Session, row: dict) -> bool:
    """处理一条推送：建单成功回写维修单，失败累计重试（最多 5 次）。"""
    payload = json.loads(row["payload"])
    try:
        result = create_ticket_remote(db, payload.get("body") or {})
        if not result["ok"]:
            raise RuntimeError(result.get("error") or "推送失败")
        t = result.get("ticket") or {}
        run(
            db,
            "UPDATE repair_order SET yidesk_ticket_id = ?, yidesk_ticket_no = ?, yidesk_ticket_url = ?, sync_status = ? WHERE id = ?",
            t.get("ticket_id"), t.get("no"), t.get("url"), "synced", payload.get("repair_id"),
        )
        run(db, "UPDATE outbox SET status = 'done', last_error = NULL WHERE id = ?", row["id"])
        return True
    except Exception as exc:  # noqa: BLE001
        attempts = int(row.get("attempts") or 0) + 1
        done = attempts >= 5
        next_retry = (datetime.now() + timedelta(seconds=60)).strftime(FMT_DT)
        run(
            db,
            "UPDATE outbox SET attempts = ?, status = ?, next_retry_at = ?, last_error = ? WHERE id = ?",
            attempts, "failed" if done else "pending", next_retry, str(exc)[:500], row["id"],
        )
        if done:
            run(db, "UPDATE repair_order SET sync_status = 'failed' WHERE id = ?", payload.get("repair_id"))
        return False


def process_pending(db: Session) -> int:
    """扫描到期任务并处理一轮（调用方负责提交）。"""
    rows = all_rows(
        db,
        "SELECT * FROM outbox WHERE status = 'pending' AND next_retry_at <= ? ORDER BY id LIMIT 20",
        now_str(),
    )
    for row in rows:
        process_one(db, row)
    return len(rows)


def retry_repair_sync(db: Session, repair_id) -> None:
    """手动重试（维修单页「重试同步」按钮）：仅失败单。"""
    rows = all_rows(db, "SELECT id, payload FROM outbox WHERE kind = 'yidesk_ticket' AND status = 'failed'")
    for row in rows:
        try:
            payload = json.loads(row["payload"])
        except ValueError:
            continue
        if str(payload.get("repair_id")) == str(repair_id):
            run(db, "UPDATE outbox SET status = 'pending', next_retry_at = ? WHERE id = ?", now_str(), row["id"])
