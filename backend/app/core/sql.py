"""SQL 访问辅助：沿用 `?` 占位符写法（内部转成 SQLAlchemy 命名参数），
返回 dict 行，便于与历史 SQL 一一对应地迁移；SQL 文本保持 SQLite / MySQL 双方言兼容。
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_QMARK = re.compile(r"\?")


def _bind(sql: str, params: tuple) -> tuple[str, dict[str, Any]]:
    if not params:
        return sql, {}
    names: list[str] = []

    def repl(_m: re.Match) -> str:
        name = f"p{len(names)}"
        names.append(name)
        return ":" + name

    return _QMARK.sub(repl, sql), {n: v for n, v in zip(names, params)}


def all_rows(db: Session, sql: str, *params: Any) -> list[dict]:
    bound, mapping = _bind(sql, params)
    return [dict(r._mapping) for r in db.execute(text(bound), mapping).fetchall()]


def one_row(db: Session, sql: str, *params: Any) -> dict | None:
    bound, mapping = _bind(sql, params)
    r = db.execute(text(bound), mapping).fetchone()
    return dict(r._mapping) if r is not None else None


def scalar(db: Session, sql: str, *params: Any) -> Any:
    row = one_row(db, sql, *params)
    if row is None:
        return None
    return next(iter(row.values()))


def run(db: Session, sql: str, *params: Any):
    bound, mapping = _bind(sql, params)
    return db.execute(text(bound), mapping)


def insert(db: Session, sql: str, *params: Any) -> int:
    res = run(db, sql, *params)
    return int(res.lastrowid or 0)
