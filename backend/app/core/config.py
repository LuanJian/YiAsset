"""应用配置：config.yaml + 环境变量覆盖。

优先级：环境变量 > config.yaml > 代码默认值。

配置文件查找顺序：AMS_CONFIG 环境变量 → 当前目录 config.yaml → 仓库根 config.yaml；
都不存在时回退同目录 config.example.yaml，保证首次启动即可用。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
UPLOADS_DIR = BACKEND_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"


class AppConfig(BaseModel):
    app_name: str = "YiAsset"
    host: str = "0.0.0.0"
    port: int = 3000
    public_base_url: str = "http://127.0.0.1:3000"
    database_url: str = ""  # 空则用 SQLite（backend/data/ams.db）
    jwt_secret: str = "please-change-me-to-a-long-random-string"
    jwt_expire_minutes: int = 12 * 60
    backup_keep: int = 14
    upload_max_mb: int = 10
    cors_origins: str = ""  # 允许跨域的来源，逗号分隔；留空表示仅同源（不启用 CORS）
    enable_docs: bool = False  # 是否开放 /docs 与 /openapi.json

    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{DATA_DIR / 'ams.db'}"


def _example_jwt_secret() -> str:
    """仓库根 config.example.yaml 里的 jwt_secret 原值（仅用于比对，不落日志）。"""
    example_path = PROJECT_ROOT / "config.example.yaml"
    if not example_path.is_file():
        return ""
    try:
        with example_path.open("r", encoding="utf-8") as f:
            return str((yaml.safe_load(f) or {}).get("jwt_secret") or "")
    except OSError:
        return ""


def _config_path() -> Path:
    env = os.environ.get("AMS_CONFIG")
    if env:
        return Path(env)
    cwd_cfg = Path.cwd() / "config.yaml"
    if cwd_cfg.is_file():
        return cwd_cfg
    root_cfg = PROJECT_ROOT / "config.yaml"
    if root_cfg.is_file():
        return root_cfg
    return cwd_cfg


def load_config() -> AppConfig:
    config_path = _config_path()
    raw: dict[str, Any] = {}
    if config_path.is_file():
        with config_path.open("r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
    else:
        example = config_path.parent / "config.example.yaml"
        if not example.is_file():
            example = PROJECT_ROOT / "config.example.yaml"
        if example.is_file():
            with example.open("r", encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}

    data = AppConfig().model_dump()
    data.update({k: v for k, v in raw.items() if k in AppConfig.model_fields})

    for env_key, field in [
        ("AMS_JWT_SECRET", "jwt_secret"),
        ("AMS_DATABASE_URL", "database_url"),
        ("AMS_HOST", "host"),
        ("AMS_PORT", "port"),
        ("AMS_PUBLIC_BASE_URL", "public_base_url"),
    ]:
        val = os.environ.get(env_key)
        if val:
            data[field] = val

    if (
        data.get("jwt_secret")
        and data.get("jwt_secret") == _example_jwt_secret()
        and not os.environ.get("AMS_JWT_SECRET")
    ):
        raise RuntimeError(
            "jwt_secret 与随仓库公开的示例值相同，等于任何人都能伪造登录令牌。"
            "请把 config.example.yaml 复制为 config.yaml 并改成随机长字符串"
            "（python3 -c \"import secrets; print(secrets.token_urlsafe(48))\"），"
            "或设置环境变量 AMS_JWT_SECRET 后再启动。"
        )
    return AppConfig(**data)


_config: AppConfig | None = None


def get_config() -> AppConfig:
    global _config
    if _config is None:
        _config = load_config()
    return _config
