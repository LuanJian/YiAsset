"""集成域：服务间 API Key 与 YiDesk 推送重试队列（outbox）。"""

from sqlalchemy import Column, Integer, String, Text

from app.models.database import Base

TS = String(19)


class ApiKey(Base):
    __tablename__ = "api_key"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    key_hash = Column(String(64), unique=True, nullable=False)
    scopes = Column(String(255), default="asset:read", server_default="asset:read")
    enabled = Column(Integer, default=1, server_default="1")
    created_at = Column(TS)
    last_used_at = Column(TS)


class Outbox(Base):
    __tablename__ = "outbox"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String(32), nullable=False)
    payload = Column(Text, nullable=False)
    status = Column(String(16), default="pending", server_default="pending")
    attempts = Column(Integer, default=0, server_default="0")
    next_retry_at = Column(TS)
    last_error = Column(String(500))
    created_at = Column(TS)
