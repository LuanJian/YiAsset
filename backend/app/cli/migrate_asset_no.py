"""存量资产编号迁移：旧「数字编码+4位流水」（如 01010001）→ 新「前缀-序号」（如 PC-0001）。

用法（在 backend 目录执行）：

    python -m app.cli.migrate_asset_no --dry-run    # 只打印新旧对照表，不写库
    python -m app.cli.migrate_asset_no              # 执行迁移（先自动备份），并输出对照 CSV

输出：data/migration-asset-no-<时间戳>.csv（新旧对照表，供 YiDesk 对齐 asset_tag）
"""

from __future__ import annotations

import re
import shutil
import sys
from datetime import datetime

from app.core.config import DATA_DIR, get_config
from app.core.sql import all_rows, run
from app.models.database import create_session, init_engine
from app.models.migrations import init_schema
from app.services.backup import create_backup

NEW_NO_RE = re.compile(r"^[A-Z]{2,6}-\d{4,5}$")


def _prefix_of(cat_id, cat_map: dict) -> str:
    c = cat_map.get(cat_id)
    if not c:
        return "OTH"
    if c.get("no_prefix"):
        return c["no_prefix"]
    if c.get("parent_id"):
        parent = cat_map.get(c["parent_id"])
        if parent and parent.get("no_prefix"):
            return parent["no_prefix"]
    return "OTH"


def main(argv: list[str]) -> int:
    dry_run = "--dry-run" in argv
    cfg = get_config()
    init_engine(cfg.resolved_database_url())
    init_schema()
    db = create_session()
    try:
        cats = all_rows(db, "SELECT id, parent_id, no_prefix, name FROM asset_category")
        cat_map = {c["id"]: c for c in cats}
        assets = all_rows(db, "SELECT id, asset_no, category_id, name FROM asset ORDER BY id")
        used = {a["asset_no"] for a in assets}
        plans = []
        seq_by_prefix: dict[str, int] = {}
        for a in assets:
            if NEW_NO_RE.match(a["asset_no"]):
                continue
            prefix = _prefix_of(a["category_id"], cat_map)
            seq_by_prefix[prefix] = seq_by_prefix.get(prefix, 0) + 1
            seq = seq_by_prefix[prefix]
            target = f"{prefix}-{str(seq).zfill(4)}"
            while target in used:
                seq += 1
                target = f"{prefix}-{str(seq).zfill(4)}"
            used.add(target)
            plans.append({"id": a["id"], "old_no": a["asset_no"], "new_no": target, "name": a["name"]})

        print(f"共 {len(assets)} 台资产，其中 {len(plans)} 台需迁移（已是新格式的跳过）\n")
        print("旧编号        → 新编号       名称")
        for p in plans:
            print(f"{p['old_no']:<13} → {p['new_no']:<12} {p['name']}")

        if dry_run:
            print("\n[dry-run] 未修改数据库。确认无误后去掉 --dry-run 执行。")
            return 0

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = create_backup()
        pre_rename = DATA_DIR / f"ams-backup-pre-rename-{ts}{backup_path.suffix}"
        shutil.copyfile(backup_path, pre_rename)
        print(f"\n[备份] {pre_rename}")

        for p in plans:
            run(db, "UPDATE asset SET asset_no = ? WHERE id = ?", p["new_no"], p["id"])
            flows = all_rows(
                db, "SELECT id, detail FROM asset_flow WHERE asset_id = ? AND detail LIKE ?", p["id"], f"%{p['old_no']}%"
            )
            for f in flows:
                run(db, "UPDATE asset_flow SET detail = ? WHERE id = ?", str(f["detail"]).replace(p["old_no"], p["new_no"]), f["id"])
        db.commit()

        csv_path = DATA_DIR / f"migration-asset-no-{ts}.csv"
        lines = ["old_asset_no,new_asset_no,asset_name"]
        for p in plans:
            lines.append(f"{p['old_no']},{p['new_no']},\"{p['name'].replace(chr(34), chr(34) * 2)}\"")
        csv_path.write_text("\ufeff" + "\n".join(lines), encoding="utf-8")

        print(f"[完成] {len(plans)} 台资产编号已迁移")
        print(f"[对照表] {csv_path}（交给 YiDesk 侧对齐 asset_tag）")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
