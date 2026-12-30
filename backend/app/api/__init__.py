"""API 路由汇总：16 组业务路由统一挂在 /api 前缀下。"""

from fastapi import APIRouter

from app.api import (
    assets,
    auth,
    borrows,
    consumables,
    dashboard,
    inventory,
    messages,
    open,
    portal,
    purchases,
    repairs,
    reports,
    returns,
    scraps,
    sys,
    transfers,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["认证"])
api_router.include_router(sys.router, prefix="/sys", tags=["系统管理"])
api_router.include_router(portal.router, prefix="/portal", tags=["员工端"])
api_router.include_router(assets.router, prefix="/assets", tags=["资产台账"])
api_router.include_router(borrows.router, prefix="/borrows", tags=["领用管理"])
api_router.include_router(transfers.router, prefix="/transfers", tags=["转移调拨"])
api_router.include_router(repairs.router, prefix="/repairs", tags=["维修工单"])
api_router.include_router(returns.router, prefix="/returns", tags=["归还验收"])
api_router.include_router(scraps.router, prefix="/scraps", tags=["报废管理"])
api_router.include_router(inventory.router, prefix="/inventory", tags=["资产盘点"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["数据看板"])
api_router.include_router(reports.router, prefix="/reports", tags=["数据看板"])
api_router.include_router(purchases.router, prefix="/purchases", tags=["采购管理"])
api_router.include_router(consumables.router, prefix="/consumables", tags=["耗材管理"])
api_router.include_router(open.router, prefix="/open", tags=["开放接口"])
api_router.include_router(messages.router, prefix="/messages", tags=["消息通知"])
