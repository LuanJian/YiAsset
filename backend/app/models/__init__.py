"""全部 SQLAlchemy 模型：导入本包即把 27 张表注册到 Base.metadata。"""

from app.models.asset import (
    Asset,
    AssetAttachment,
    AssetCategory,
    AssetFlow,
    ScrapRecord,
    StorageArea,
)
from app.models.consumable import Consumable, ConsumableRecord
from app.models.flow import (
    AssetBorrow,
    AssetTransfer,
    InventoryDiff,
    InventoryItem,
    InventoryTask,
    Message,
    PurchaseOrder,
    RepairOrder,
    ReturnRequest,
)
from app.models.integration import ApiKey, Outbox
from app.models.system import (
    Notice,
    SysDept,
    SysLog,
    SysPermission,
    SysRole,
    SysRolePermission,
    SysSetting,
    SysUser,
)

__all__ = [
    "ApiKey",
    "Asset",
    "AssetAttachment",
    "AssetBorrow",
    "AssetCategory",
    "AssetFlow",
    "AssetTransfer",
    "Consumable",
    "ConsumableRecord",
    "InventoryDiff",
    "InventoryItem",
    "InventoryTask",
    "Message",
    "Notice",
    "Outbox",
    "PurchaseOrder",
    "RepairOrder",
    "ReturnRequest",
    "ScrapRecord",
    "StorageArea",
    "SysDept",
    "SysLog",
    "SysPermission",
    "SysRole",
    "SysRolePermission",
    "SysSetting",
    "SysUser",
]
