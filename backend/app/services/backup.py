"""数据备份：SQLite 用在线备份 API；MySQL 用 mysqldump。"""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from app.core.config import BACKUP_DIR, get_config
from app.models.database import get_engine

NAME_RE = re.compile(r"^ams-backup-[\d-]+\.(db|sql)$")


def _mysqldump(database_url, target: Path) -> None:
    exe = shutil.which("mysqldump")
    if not exe:
        raise RuntimeError("MySQL 备份需要 mysqldump 命令（请安装 mysql-client，或使用数据库侧备份方案）")
    env = dict(os.environ)
    if database_url.password:
        env["MYSQL_PWD"] = str(database_url.password)
    cmd = [
        exe, "-h", database_url.host or "127.0.0.1", "-P", str(database_url.port or 3306),
        "-u", database_url.username or "root", "--single-transaction", "--default-character-set=utf8mb4",
        str(database_url.database),
    ]
    with target.open("wb") as out:
        proc = subprocess.run(cmd, stdout=out, stderr=subprocess.PIPE, env=env)
    if proc.returncode != 0:
        target.unlink(missing_ok=True)
        raise RuntimeError("mysqldump 失败：" + proc.stderr.decode("utf-8", "ignore")[:200])


def _prune(keep: int) -> None:
    files = sorted(f for f in os.listdir(BACKUP_DIR) if NAME_RE.match(f))
    while len(files) > max(1, keep):
        try:
            (BACKUP_DIR / files.pop(0)).unlink()
        except OSError:
            break


def create_backup() -> Path:
    """生成一份备份文件，返回绝对路径；超出保留数时清理最旧的。"""
    cfg = get_config()
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    url = get_engine().url
    if url.get_backend_name() == "sqlite":
        target = BACKUP_DIR / f"ams-backup-{ts}.db"
        src = sqlite3.connect(str(url.database))
        try:
            dst = sqlite3.connect(str(target))
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
    else:
        target = BACKUP_DIR / f"ams-backup-{ts}.sql"
        _mysqldump(url, target)
    _prune(cfg.backup_keep)
    return target


def list_backups() -> list[dict]:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for name in os.listdir(BACKUP_DIR):
        if not NAME_RE.match(name):
            continue
        p = BACKUP_DIR / name
        st = p.stat()
        items.append({
            "name": name,
            "size": st.st_size,
            "created_at": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    items.sort(key=lambda x: x["name"], reverse=True)
    return items
