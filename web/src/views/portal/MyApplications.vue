<template>
  <div class="page-card">
    <div class="toolbar">
      <el-radio-group v-model="query.type" @change="load(1)">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="borrow">领用</el-radio-button>
        <el-radio-button value="transfer">转移</el-radio-button>
        <el-radio-button value="repair">维修</el-radio-button>
        <el-radio-button value="return">归还</el-radio-button>
      </el-radio-group>
      <el-select v-model="query.status" placeholder="状态" style="width: 130px" clearable @change="load(1)">
        <el-option v-for="s in statusOptions" :key="s.value" :label="s.label" :value="s.value" />
      </el-select>
    </div>
    <el-table :data="list" v-loading="loading">
      <el-table-column prop="no" label="单号" width="140" />
      <el-table-column label="类型" width="90">
        <template #default="{ row }"><el-tag size="small">{{ row.type_name }}</el-tag></template>
      </el-table-column>
      <el-table-column label="资产" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">{{ row.asset_name }}<span class="muted">（{{ row.asset_no }}）</span></template>
      </el-table-column>
      <el-table-column prop="reason" label="申请事由" min-width="130" show-overflow-tooltip />
      <el-table-column label="当前状态" width="150">
        <template #default="{ row }">
          <el-tag size="small" :type="statusTag(row)">{{ statusText(row) }}</el-tag>
          <el-tag v-if="row.overdue_days" size="small" type="danger" style="margin-left: 4px">逾期 {{ row.overdue_days }} 天</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="提交时间" width="160" />
      <el-table-column label="操作" width="112" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-button size="small" type="primary" plain @click="openProgress(row)">查看进度</el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="progressDialog" title="申请进度" class="dlg-md">
      <template v-if="current">
        <el-descriptions :column="1" border size="small" style="margin-bottom: 16px">
          <el-descriptions-item label="单号">{{ current.no }}</el-descriptions-item>
          <el-descriptions-item label="类型">{{ current.type_name }}</el-descriptions-item>
          <el-descriptions-item label="资产">{{ current.asset_name }}（{{ current.asset_no }}）</el-descriptions-item>
          <el-descriptions-item label="事由">{{ current.reason || '-' }}</el-descriptions-item>
        </el-descriptions>
        <el-steps :active="stepActive(current)" align-center :process-status="current.status === 'rejected' ? 'error' : 'finish'">
          <el-step v-for="s in steps(current.type)" :key="s" :title="s" />
        </el-steps>
        <el-alert v-if="current.status === 'rejected'" type="error" :closable="false" style="margin-top: 14px"
          :title="`申请被拒绝：${current.approve_remark || current.accept_remark || '无'}`" />
        <el-alert v-else-if="current.current_stage === 'dept' && current.status === 'pending'" type="warning" :closable="false"
          style="margin-top: 14px" title="正在等待部门负责人审批，通过后将转资产管理员审核" />
        <el-alert v-else-if="stepActive(current) >= steps(current.type).length" type="success" :closable="false" style="margin-top: 14px" title="流程已全部完成" />
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, reactive } from 'vue'
import http from '../../api'
import { BORROW_STATUS, TRANSFER_STATUS, REPAIR_STATUS, RETURN_STATUS, BORROW_STATUS_TAG, TRANSFER_STATUS_TAG, REPAIR_STATUS_TAG, RETURN_STATUS_TAG } from '../../utils/status'
import TablePager from '../../components/TablePager.vue'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const progressDialog = ref(false)
const current = ref(null)
const query = reactive({ type: '', status: null, page: 1, page_size: 30 })

const statusMap = { borrow: [BORROW_STATUS, BORROW_STATUS_TAG], transfer: [TRANSFER_STATUS, TRANSFER_STATUS_TAG], repair: [REPAIR_STATUS, REPAIR_STATUS_TAG], return: [RETURN_STATUS, RETURN_STATUS_TAG] }

const statusOptions = computed(() => {
  if (!query.type) {
    const seen = new Map()
    for (const [, [m]] of Object.entries(statusMap)) for (const [k, v] of Object.entries(m)) seen.set(k, v)
    return [...seen].map(([value, label]) => ({ value, label }))
  }
  return Object.entries(statusMap[query.type][0]).map(([value, label]) => ({ value, label }))
})

const statusText = (row) => (statusMap[row.type]?.[0] || {})[row.status] || row.status
const statusTag = (row) => (statusMap[row.type]?.[1] || {})[row.status] || 'info'

const steps = (type) => ({
  borrow: ['提交申请', '管理员审批', '资产发放', '归还完成'],
  transfer: ['提交申请', '管理员审批', '转移完成'],
  repair: ['提交报修', '受理维修', '维修完成'],
  return: ['提交申请', '验收入库']
}[type] || [])

const stepActive = (row) => ({
  borrow: { pending: row.current_stage === 'dept' ? 1 : 0, approved: 1, issued: 2, returned: 4, rejected: 1 },
  transfer: { pending: row.current_stage === 'dept' ? 1 : 0, pending_confirm: 2, completed: 3, rejected: 1 },
  repair: { pending: 0, repairing: 1, completed: 3, scrapped: 2 },
  return: { pending: 0, accepted: 2, rejected: 1 }
}[row.type] || {})[row.status] ?? 0

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/portal/my-applications', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
function openProgress(row) {
  current.value = row
  progressDialog.value = true
}
onMounted(() => load())
</script>
