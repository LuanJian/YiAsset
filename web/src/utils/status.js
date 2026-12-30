/** 状态 → 中文文案 / Element 标签色 */
export const ASSET_STATUS = { in_stock: '在库', in_use: '在用', repair: '维修中', return_pending: '待归还验收', scrap_pending: '报废审批中', scrapped: '已报废' }
export const ASSET_STATUS_TAG = { in_stock: 'success', in_use: 'primary', repair: 'warning', return_pending: 'info', scrap_pending: 'warning', scrapped: 'danger' }

export const DISPOSAL_TYPE = ['报废', '出售', '捐赠', '置换']
export const DIFF_TYPE = { missing: '未找到', abnormal: '位置异常', surplus: '盘盈' }
export const DIFF_TYPE_TAG = { missing: 'danger', abnormal: 'warning', surplus: 'primary' }
export const DIFF_HANDLE = { recovered: '找回（恢复在册）', scrap_apply: '转报废申请', closed: '确认关闭' }

export const BORROW_STATUS = { pending: '待审批', approved: '待发放', rejected: '已拒绝', issued: '已发放', returned: '已归还' }
export const BORROW_STATUS_TAG = { pending: 'warning', approved: 'primary', rejected: 'danger', issued: 'success', returned: 'info' }

export const TRANSFER_STATUS = { pending: '待审批', pending_confirm: '待签收', rejected: '已拒绝', completed: '已完成', cancelled: '已撤销' }
export const TRANSFER_STATUS_TAG = { pending: 'warning', pending_confirm: 'primary', rejected: 'danger', completed: 'success', cancelled: 'info' }

export const PURCHASE_STATUS = { pending: '待审批', approved: '待到货', rejected: '已拒绝', received: '已入库', cancelled: '已撤回' }
export const PURCHASE_STATUS_TAG = { pending: 'warning', approved: 'primary', rejected: 'danger', received: 'success', cancelled: 'info' }

export const REPAIR_STATUS = { pending: '待受理', repairing: '维修中', completed: '已完成', scrapped: '已转报废' }
export const REPAIR_STATUS_TAG = { pending: 'warning', repairing: 'primary', completed: 'success', scrapped: 'danger' }

export const RETURN_STATUS = { pending: '待验收', accepted: '已验收', rejected: '已拒绝' }
export const RETURN_STATUS_TAG = { pending: 'warning', accepted: 'success', rejected: 'danger' }

export const INV_RESULT = { pending: '未盘', normal: '正常', abnormal: '位置异常', missing: '未找到' }
export const INV_RESULT_TAG = { pending: 'info', normal: 'success', abnormal: 'warning', missing: 'danger' }

export const FLOW_ACTION_TAG = {
  入库: 'success', 领用申请: 'warning', 领用审批: 'primary', 领用发放: 'success',
  转移申请: 'warning', 转移审批: 'primary', 转移: 'primary', 调拨: 'primary',
  报修: 'warning', 送修受理: 'primary', 维修完成: 'success',
  归还申请: 'warning', 归还验收: 'primary', '归还验收入库': 'success',
  报废: 'danger', 转报废: 'danger', 盘点: 'info', 盘点异常: 'danger', 盘点更正: 'warning', 信息变更: 'info'
}

/* 通用审批状态（报废审批等单据复用） */
export const APPROVE_STATUS = { pending: '待审批', approved: '已通过', rejected: '已拒绝' }
export const APPROVE_STATUS_TAG = { pending: 'warning', approved: 'success', rejected: 'danger' }

/* 盘点任务状态 */
export const INV_TASK_STATUS = { in_progress: '盘点中', completed: '已完成', cancelled: '已取消' }
export const INV_TASK_STATUS_TAG = { in_progress: 'warning', completed: 'success', cancelled: 'info' }

/* 公告状态 */
export const NOTICE_STATUS = { published: '已发布', draft: '草稿' }
export const NOTICE_STATUS_TAG = { published: 'success', draft: 'info' }

/* 启用/停用（value 传 !!row.status 归一为布尔，取值时自动转字符串键） */
export const ENABLE_STATUS = { true: '启用', false: '停用' }
export const ENABLE_STATUS_TAG = { true: 'success', false: 'info' }

/* 角色标签色（文案取自角色表，仅定色；未知角色由 StatusTag 兜底 info） */
export const ROLE_TAG = { sys_admin: 'danger', asset_admin: 'warning', employee: 'primary' }

/* 转移/调拨单类型 */
export const TRANSFER_TYPE = { transfer: '员工转移', allocate: '管理员调拨' }
export const TRANSFER_TYPE_TAG = { transfer: 'warning', allocate: 'primary' }

/* 耗材出入库类型 */
export const CONSUMABLE_RECORD_TYPE = { in: '入库', out: '出库' }
export const CONSUMABLE_RECORD_TYPE_TAG = { in: 'success', out: 'warning' }
