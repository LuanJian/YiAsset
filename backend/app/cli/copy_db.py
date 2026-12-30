"""把当前数据库（config.yaml 的 database_url）的全部业务数据复制到目标库。

典型用途：SQLite → MySQL 迁移。先按目标库配置启动一次服务（或直接执行本命令，会自动建表），再复制数据。

用法（在 backend 目录执行）：

    python -m app.cli.copy_db --target "mysql+pymysql://user:pass@127.0.0.1:3306/yiasset?charset=utf8mb4"
    python -m app.cli.copy_db --target "mysql+pymysql://..." --truncate   # 先清空目标库同名表再写入

说明：按主键顺序全量复制 27 张表（ID 保持不变，自增序列随后续插入自然延续）；附件文件需手工拷贝 uploads/。
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import create_engine, delete, insert, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  注册全部模型
from app.core.config import get_config
from app.models.database import Base, get_engine, init_engine


def copy_all(source_engine, target_engine, truncate: bool = False) -> dict[str, int]:
    Base.metadata.create_all(target_engine)
    tables = list(Base.metadata.sorted_tables)
    counts: dict[str, int] = {}
    with source_engine.connect() as src, target_engine.begin() as dst:
        if truncate:
            for table in reversed(tables):
                dst.execute(delete(table))
        for table in tables:
            rows = [dict(r._mapping) for r in src.execute(select(table)).fetchall()]
            if rows:
                for i in range(0, len(rows), 500):
                    dst.execute(insert(table), rows[i:i + 500])
            counts[table.name] = len(rows)
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="复制当前库全部数据到目标库（SQLite → MySQL 迁移用）")
    parser.add_argument("--target", required=True, help="目标库 SQLAlchemy URL，如 mysql+pymysql://user:pass@host:3306/yiasset?charset=utf8mb4")
    parser.add_argument("--truncate", action="store_true", help="写入前清空目标库同名表")
    args = parser.parse_args(argv)

    cfg = get_config()
    init_engine(cfg.resolved_database_url())
    source_engine = get_engine()
    target_engine = create_engine(args.target, pool_pre_ping=True)
    counts = copy_all(source_engine, target_engine, args.truncate)
    total = sum(counts.values())
    for name, n in counts.items():
        print(f"  {name:<20} {n}")
    print(f"[完成] 共 {len(counts)} 张表、{total} 行已复制到目标库")
    return 0


if __name__ == "__main__":
    sys.exit(main())
