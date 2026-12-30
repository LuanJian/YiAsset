"""系统设置（sys_setting 键值表）读写。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.sql import all_rows, one_row, run


def get_settings(db: Session) -> dict[str, str]:
    return {r["key"]: r["value"] for r in all_rows(db, "SELECT `key`, value FROM sys_setting")}


def set_settings(db: Session, entries: dict[str, str]) -> None:
    for key, value in entries.items():
        exists = one_row(db, "SELECT `key` FROM sys_setting WHERE `key` = ?", key)
        if exists:
            run(db, "UPDATE sys_setting SET value = ? WHERE `key` = ?", value, key)
        else:
            run(db, "INSERT INTO sys_setting (`key`, value) VALUES (?, ?)", key, value)
