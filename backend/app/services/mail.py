"""邮件通知（SMTP）：设置页测试邮件 + 按角色发送通知。"""

from __future__ import annotations

import re
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.core.respond import BizError, parse_int
from app.core.sql import all_rows
from app.services.settings import get_settings

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _mailer(db: Session) -> dict | None:
    cfg = get_settings(db)
    if cfg.get("mail_enabled") != "on" or not cfg.get("smtp_host"):
        return None
    port = parse_int(cfg.get("smtp_port"), 465) or 465
    user = cfg.get("smtp_user") or ""
    return {
        "host": cfg["smtp_host"],
        "port": port,
        "user": user,
        "password": cfg.get("smtp_pass") or "",
        "from": cfg.get("smtp_from") or user or "ams@company.internal",
    }


def _send(mailer: dict, to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mailer["from"]
    msg["To"] = to
    msg.set_content(body)
    if mailer["port"] == 465:
        with smtplib.SMTP_SSL(mailer["host"], mailer["port"], timeout=8) as smtp:
            if mailer["user"]:
                smtp.login(mailer["user"], mailer["password"])
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(mailer["host"], mailer["port"], timeout=8) as smtp:
            smtp.starttls()  # 不支持 STARTTLS 时直接失败，绝不降级为明文登录
            if mailer["user"]:
                smtp.login(mailer["user"], mailer["password"])
            smtp.send_message(msg)


def send_mail_test(db: Session, to) -> dict:
    """发送测试邮件（设置页调用）。"""
    if not to or not _EMAIL_RE.match(str(to)):
        raise BizError("请填写有效的收件邮箱")
    mailer = _mailer(db)
    if not mailer:
        raise BizError("邮件通知未启用或 SMTP 服务器未配置")
    try:
        _send(mailer, str(to), "【企业资产管理系统】测试邮件", "这是一封测试邮件，收到即表示邮件通知配置成功。")
        return {"ok": True, "detail": "邮件已发送，请查收"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detail": f"发送失败：{str(exc)[:200]}"}


def send_mail_to_role(db: Session, role_code: str, title: str, content: str) -> None:
    """给某角色下留有邮箱的启用用户发送通知邮件。"""
    mailer = _mailer(db)
    if not mailer:
        return
    users = all_rows(
        db,
        """SELECT u.email FROM sys_user u JOIN sys_role r ON u.role_id = r.id
           WHERE r.code = ? AND u.status = 1 AND u.email IS NOT NULL AND u.email != ''""",
        role_code,
    )
    for u in users:
        try:
            _send(mailer, u["email"], f"【资产管理】{title}", content)
        except Exception:  # noqa: BLE001
            pass
