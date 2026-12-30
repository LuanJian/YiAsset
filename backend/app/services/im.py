"""IM 群机器人推送（企业微信 / 钉钉 / 飞书）与 Webhook 地址安全校验（防 SSRF）。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import re
import socket
import threading
import time
from urllib.parse import quote, urlsplit

import httpx
from sqlalchemy.orm import Session

from app.core.respond import BizError
from app.core.sql import all_rows
from app.models.database import create_session
from app.services.helpers import notify_user
from app.services.settings import get_settings

_BLOCKED_HOSTNAMES = {"localhost", "0.0.0.0", "metadata.google.internal"}


def _is_public_ip(ip_str: str) -> bool:
    """是否公网单播地址；IPv4 映射的 IPv6 先还原为 IPv4 再判断。"""
    try:
        ip = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return False
    return ip.is_global


def _resolve_target(raw) -> tuple[str, str, int, list[str]]:
    """校验 Webhook 地址并返回 (原地址, 主机名, 端口, 已校验的公网 IP 列表)。"""
    text_ = str(raw or "").strip()
    try:
        u = urlsplit(text_)
        hostname = u.hostname
        port = u.port
    except ValueError:
        raise BizError("Webhook 地址格式不正确")
    if not u.scheme or not u.netloc or hostname is None:
        raise BizError("Webhook 地址格式不正确")
    if u.username or u.password:
        raise BizError("Webhook 地址不允许包含用户名或密码")
    scheme = u.scheme.lower()
    if scheme not in ("http", "https"):
        raise BizError("Webhook 仅支持 http/https 协议")
    h = hostname.lower().strip("[]")
    if h in _BLOCKED_HOSTNAMES or h.endswith(".local") or h.endswith(".internal") or h.endswith(".localhost"):
        raise BizError("不允许指向内网/本机地址")
    if re.match(r"^(127\.|10\.|192\.168\.|169\.254\.|172\.(1[6-9]|2\d|3[01])\.)", h):
        raise BizError("不允许指向内网/本机地址")
    port = port or (443 if scheme == "https" else 80)
    if not (1 <= int(port) <= 65535):
        raise BizError("Webhook 端口不合法")
    try:
        infos = socket.getaddrinfo(h, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError):
        raise BizError("Webhook 地址无法解析，请检查域名")
    if not infos:
        raise BizError("Webhook 地址无法解析，请检查域名")
    ips: list[str] = []
    for info in infos:
        ip = str(info[4][0])
        if not _is_public_ip(ip):
            raise BizError("不允许指向内网/本机地址")
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise BizError("Webhook 地址无法解析，请检查域名")
    return text_, h, int(port), ips


def validate_webhook_url(raw) -> str:
    """校验 Webhook 地址：仅 http/https，且解析后的每个 IP 都必须是公网地址。"""
    return _resolve_target(raw)[0]


def _post_webhook(raw_url: str, payload: dict, timeout: float = 8.0) -> httpx.Response:
    """把连接固定到已校验的公网 IP 上发送（防 DNS rebinding / TOCTOU），保留原 Host 与 TLS SNI 校验。"""
    url, host, port, ips = _resolve_target(raw_url)
    u = urlsplit(url)
    scheme = u.scheme.lower()
    default_port = 443 if scheme == "https" else 80
    host_header = u.netloc
    last_exc: Exception | None = None
    with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        for ip in ips:
            pinned_host = f"[{ip}]" if ":" in ip else ip
            netloc = pinned_host if port == default_port else f"{pinned_host}:{port}"
            pinned_url = u._replace(netloc=netloc, fragment="").geturl()
            headers = {"Content-Type": "application/json", "Host": host_header}
            extensions = {"sni_hostname": host} if scheme == "https" else None
            try:
                resp = client.post(pinned_url, json=payload, headers=headers, extensions=extensions)
                resp.read()
                return resp
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
                last_exc = exc
                continue
    raise last_exc or httpx.ConnectError("Webhook 连接失败")


def build_payload(im_type: str, title: str, content: str) -> dict:
    if im_type == "wecom":
        return {"msgtype": "markdown", "markdown": {"content": f"**{title}**\n{content}"}}
    if im_type == "dingtalk":
        return {"msgtype": "markdown", "markdown": {"title": title, "text": f"## {title}\n\n{content}"}}
    return {"msg_type": "text", "content": {"text": f"{title}\n{content}"}}


def sign_dingtalk_url(url: str, secret: str) -> str:
    ts = int(time.time() * 1000)
    sign = base64.b64encode(
        hmac.new(secret.encode("utf-8"), f"{ts}\n{secret}".encode("utf-8"), hashlib.sha256).digest()
    ).decode("utf-8")
    return url + ("&" if "?" in url else "?") + f"timestamp={ts}&sign={quote(sign, safe='')}"


def send_im_test(im_type: str, url: str, secret: str | None) -> dict:
    """发送测试消息（供设置页调用，返回上游响应摘要）。"""
    final_url = sign_dingtalk_url(url, secret) if im_type == "dingtalk" and secret else url
    payload = build_payload(im_type, "企业资产管理系统", "这是一条测试消息，收到即表示 IM 推送配置成功。")
    try:
        resp = _post_webhook(final_url, payload, timeout=8.0)
    except BizError as exc:
        return {"ok": False, "detail": exc.msg}
    except httpx.HTTPError as exc:
        return {"ok": False, "detail": f"发送失败：{str(exc)[:200]}"}
    text_ = resp.text
    try:
        j = resp.json()
        errcode = j.get("errcode", j.get("code", resp.status_code))
        if errcode == 0:
            return {"ok": True, "detail": "上游确认接收成功"}
        return {"ok": False, "detail": f"上游返回码 {errcode}：{str(j.get('errmsg') or j.get('msg') or '')[:200]}"}
    except ValueError:
        return {"ok": resp.is_success, "detail": text_[:300]}


def push_im(db: Session, title: str, content: str) -> dict:
    """向配置的 IM 群机器人推送消息（未配置/失败静默，不影响主流程）。"""
    try:
        cfg = get_settings(db)
        im_type = cfg.get("im_type")
        if not im_type or im_type == "off" or not cfg.get("im_webhook_url"):
            return {"sent": False, "reason": "未配置"}
        final_url = cfg["im_webhook_url"]
        if im_type == "dingtalk" and cfg.get("im_webhook_secret"):
            final_url = sign_dingtalk_url(final_url, cfg["im_webhook_secret"])
        _post_webhook(final_url, build_payload(im_type, title, content), timeout=8.0)
        return {"sent": True}
    except Exception as exc:  # noqa: BLE001
        return {"sent": False, "reason": str(exc)}


def _push_async(role_code: str | None, title: str, content: str) -> None:
    """后台线程：IM 群推送 +（可选）邮件通知，各自新建会话，失败静默。"""
    db = create_session()
    try:
        push_im(db, title, content)
        if role_code:
            from app.services.mail import send_mail_to_role

            send_mail_to_role(db, role_code, title, content)
    except Exception:  # noqa: BLE001
        pass
    finally:
        db.close()


def push_im_async(title: str, content: str) -> None:
    """后台线程推送 IM（不阻塞主流程，失败静默）。"""
    threading.Thread(target=_push_async, args=(None, title, content), daemon=True).start()


def notify_role_with_im(
    db: Session,
    role_code: str,
    title: str,
    content: str,
    type_: str = "system",
    ref_type: str | None = None,
    ref_id=None,
) -> None:
    """站内通知管理角色 + IM 群推送 + 邮件通知（用于新增待办场景）。"""
    users = all_rows(
        db,
        """SELECT u.id FROM sys_user u JOIN sys_role r ON u.role_id = r.id
           WHERE r.code = ? AND u.status = 1""",
        role_code,
    )
    for u in users:
        notify_user(db, u["id"], title, content, type_, ref_type, ref_id)
    threading.Thread(target=_push_async, args=(role_code, title, content), daemon=True).start()
