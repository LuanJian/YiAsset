"""建表与增量迁移：create_all 建缺失表；旧库补列；数据修正。"""

from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

import app.models  # noqa: F401  注册 27 张表到 Base.metadata
from app.core.sql import insert, one_row, run
from app.models.database import Base, get_engine

# 旧库补列（列已存在则跳过；SQLite / MySQL 通用 ADD COLUMN 语法）
COLUMNS = [
    ("asset_category", "no_prefix", "VARCHAR(16)"),
    ("repair_order", "yidesk_ticket_id", "INTEGER"),
    ("repair_order", "yidesk_ticket_no", "VARCHAR(64)"),
    ("repair_order", "yidesk_ticket_url", "VARCHAR(255)"),
    ("repair_order", "sync_status", "VARCHAR(20)"),
    ("asset", "warranty_until", "VARCHAR(10)"),
    ("asset", "warranty_notified", "INTEGER DEFAULT 0"),
    ("asset_borrow", "overdue_notified", "INTEGER DEFAULT 0"),
    ("asset_borrow", "current_stage", "VARCHAR(16) DEFAULT 'admin'"),
    ("asset_borrow", "dept_approver_id", "INTEGER"),
    ("asset_borrow", "dept_approve_time", "VARCHAR(19)"),
    ("asset_borrow", "dept_approve_remark", "VARCHAR(500)"),
    ("asset_borrow", "pre_notified", "INTEGER DEFAULT 0"),
    ("asset_transfer", "current_stage", "VARCHAR(16) DEFAULT 'admin'"),
    ("asset_transfer", "dept_approver_id", "INTEGER"),
    ("asset_transfer", "dept_approve_time", "VARCHAR(19)"),
    ("asset_transfer", "dept_approve_remark", "VARCHAR(500)"),
    ("sys_dept", "leader_user_id", "INTEGER"),
    ("sys_user", "managed_dept_ids", "VARCHAR(255)"),
    ("sys_user", "token_epoch", "INTEGER DEFAULT 0"),
    ("inventory_item", "photo_path", "VARCHAR(255)"),
    ("inventory_task", "target_user_id", "INTEGER"),
    ("asset", "depreciation_years", "FLOAT"),
    ("asset", "residual_rate", "FLOAT"),
    ("asset", "depreciation_start", "VARCHAR(10)"),
    ("scrap_record", "disposal_type", "VARCHAR(32)"),
    ("scrap_record", "disposal_income", "FLOAT"),
    ("scrap_record", "approve_status", "VARCHAR(20) DEFAULT 'approved'"),
    ("scrap_record", "approver_id", "INTEGER"),
    ("scrap_record", "approve_time", "VARCHAR(19)"),
    ("scrap_record", "approve_remark", "VARCHAR(500)"),
    ("scrap_record", "from_status", "VARCHAR(32)"),
]

# 旧版拼音分类编码 → 数字编码（大类 2 位 + 中类 2 位）
CAT_CODE_MIGRATION = [
    ("DZ", "01"), ("JJ", "02"), ("BJB", "0101"), ("XSQ", "0102"),
    ("DYJ", "0103"), ("BGZ", "0201"), ("BGY", "0202"), ("WJG", "0203"),
]


def ensure_columns() -> None:
    engine = get_engine()
    tables = set(inspect(engine).get_table_names())
    for table, column, ddl in COLUMNS:
        if table not in tables:
            continue
        cols = {c["name"] for c in inspect(engine).get_columns(table)}
        if column in cols:
            continue
        try:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        except (OperationalError, ProgrammingError):
            pass  # 并发启动或列已存在：忽略


def init_schema() -> None:
    engine = get_engine()
    Base.metadata.create_all(engine)
    ensure_columns()


def run_data_migrations(db: Session) -> None:
    for old_code, new_code in CAT_CODE_MIGRATION:
        run(db, "UPDATE asset_category SET code = ? WHERE code = ?", new_code, old_code)
    # 旧库补充：资产管理员授予采购权限（新权限点引入前的库）
    p = one_row(db, "SELECT id FROM sys_permission WHERE code = ?", "purchase:manage")
    role = one_row(db, "SELECT id FROM sys_role WHERE code = ?", "asset_admin")
    if p and role and not one_row(
        db, "SELECT 1 AS x FROM sys_role_permission WHERE role_id = ? AND permission_id = ?", role["id"], p["id"]
    ):
        insert(db, "INSERT INTO sys_role_permission (role_id, permission_id) VALUES (?,?)", role["id"], p["id"])
    # 打通规范 §2.3：按根分类 code 填默认编号前缀（仅填空值）
    for root_code, prefix in (("01", "PC"), ("02", "PER")):
        root = one_row(db, "SELECT id FROM asset_category WHERE code = ? AND parent_id IS NULL", root_code)
        if root:
            run(
                db,
                "UPDATE asset_category SET no_prefix = ? WHERE parent_id IS NULL AND id = ? AND (no_prefix IS NULL OR no_prefix = '')",
                prefix, root["id"],
            )
