"""密码哈希（bcrypt）与 JWT 签发/校验/吊销。"""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_config

# 已登出令牌（jti）的内存黑名单：单进程部署足够；进程重启后自然清空。
_REVOKED: dict[str, float] = {}
_REVOKED_LOCK = threading.Lock()


def hash_password(plain: str) -> str:
    # bcrypt 只取前 72 字节：超长口令按 bcryptjs 的习惯截断，避免底层抛错
    raw = plain.encode("utf-8")[:72]
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(plain: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode("utf-8")[:72], hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: int, token_epoch: int = 0) -> str:
    """签发登录令牌：{id, epoch}，默认 12 小时有效；epoch 随改密/重置口令递增以作废旧令牌。"""
    cfg = get_config()
    now = datetime.now(timezone.utc)
    payload = {
        "id": int(user_id),
        "epoch": int(token_epoch or 0),
        "iat": now,
        "exp": now + timedelta(minutes=cfg.jwt_expire_minutes),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, cfg.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token,
            get_config().jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "iat", "jti", "id"]},
        )
    except jwt.PyJWTError:
        return None


def revoke_token(token: str) -> None:
    """登出时把令牌 jti 加入黑名单直至其自然过期。"""
    payload = decode_token(token)
    if not payload:
        return
    jti = payload.get("jti")
    if not jti:
        return
    exp = float(payload.get("exp") or (time.time() + 12 * 3600))
    now = time.time()
    with _REVOKED_LOCK:
        for k in [k for k, v in _REVOKED.items() if v <= now]:
            _REVOKED.pop(k, None)
        _REVOKED[str(jti)] = exp


def is_token_revoked(jti: str | None) -> bool:
    if not jti:
        return False
    now = time.time()
    with _REVOKED_LOCK:
        exp = _REVOKED.get(str(jti))
        if exp is None:
            return False
        if exp <= now:
            _REVOKED.pop(str(jti), None)
            return False
        return True
