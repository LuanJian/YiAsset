"""不删库重置账号口令。

在 backend 目录执行（口令不回显，不会进命令参数）：

    python -m app.cli.reset_password

无交互环境可改为环境变量（用完即弃，不要写进配置文件）：

    AMS_RESET_USERNAME=admin AMS_RESET_PASSWORD=... python -m app.cli.reset_password
"""

from __future__ import annotations

import getpass
import os
import sys

from app.core.config import get_config
from app.core.security import hash_password
from app.models.database import create_session, init_engine
from app.models.migrations import init_schema


def reset_password(username: str, new_password: str) -> None:
    from app.core.clock import now_str
    from app.core.sql import one_row, run

    name = (username or "").strip()
    if not name:
        raise ValueError("请填写用户名")
    if len(new_password or "") < 8 or not any(c.isalpha() for c in new_password) or not any(c.isdigit() for c in new_password):
        raise ValueError("新口令至少 8 位，且须同时包含字母和数字")
    if len((new_password or "").encode("utf-8")) > 72:
        raise ValueError("新口令过长（最多 72 字节）")
    db = create_session()
    try:
        user = one_row(db, "SELECT id FROM sys_user WHERE username = ?", name)
        if not user:
            raise ValueError("没有这个账号")
        run(
            db,
            """UPDATE sys_user SET password_hash = ?, failed_attempts = 0, locked_until = NULL,
               token_epoch = COALESCE(token_epoch, 0) + 1, updated_at = ? WHERE id = ?""",
            hash_password(new_password), now_str(), user["id"],
        )
        db.commit()
    finally:
        db.close()


def main() -> int:
    username = os.environ.get("AMS_RESET_USERNAME", "").strip()
    password = os.environ.get("AMS_RESET_PASSWORD", "")
    if not username or not password:
        if not sys.stdin.isatty():
            print("请在终端中运行，或同时设置 AMS_RESET_USERNAME 与 AMS_RESET_PASSWORD", file=sys.stderr)
            return 1
        username = input("用户名: ").strip()
        password = getpass.getpass("新口令: ")
        again = getpass.getpass("再输入一次: ")
        if password != again:
            print("两次输入不一致", file=sys.stderr)
            return 1
    cfg = get_config()
    init_engine(cfg.resolved_database_url())
    init_schema()
    try:
        reset_password(username, password)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"已重置 {username} 的口令，同时解除登录锁定。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
