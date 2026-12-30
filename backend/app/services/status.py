"""资产状态与中文标签的统一映射（接口、导出共用，避免多处各写一份）。"""

from __future__ import annotations

ASSET_STATUSES = ["in_stock", "in_use", "repair", "transferring", "return_pending", "scrap_pending", "scrapped"]

ASSET_STATUS_TEXT: dict[str, str] = {
    "in_stock": "在库",
    "in_use": "在用",
    "repair": "维修中",
    "transferring": "调拨中",
    "return_pending": "待归还验收",
    "scrap_pending": "报废审批中",
    "scrapped": "已报废",
}
