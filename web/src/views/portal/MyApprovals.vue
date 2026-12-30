<template>
  <div class="page-card">
    <div class="toolbar"><h3 style="margin: 0">我的审批（部门负责人）</h3></div>
    <el-alert v-if="!loading && !list.length" type="success" :closable="false" title="暂无待您部门审批的申请" show-icon />
    <el-table :data="list" v-loading="loading">
      <el-table-column prop="no" label="单号" width="140" />
      <el-table-column label="类型" width="90">
        <template #default="{ row }"><el-tag size="small">{{ row.type_name }}</el-tag></template>
      </el-table-column>
      <el-table-column label="资产" min-width="130" show-overflow-tooltip>
        <template #default="{ row }">{{ row.asset_name }}<span class="muted">（{{ row.asset_no }}）</span></template>
      </el-table-column>
      <el-table-column prop="applicant_name" label="申请人" width="90" show-overflow-tooltip />
      <el-table-column prop="reason" label="事由" min-width="120" show-overflow-tooltip />
      <el-table-column prop="expect_return_date" label="预计归还" width="110">
        <template #default="{ row }">{{ row.expect_return_date || '-' }}</template>
      </el-table-column>
      <el-table-column prop="created_at" label="提交时间" width="160" />
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-button size="small" type="primary" plain @click="act(row, 'approve')">通过</el-button>
            <el-button size="small" type="danger" plain @click="act(row, 'reject')">拒绝</el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'

const list = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  try { list.value = await http.get('/portal/my-approvals') } finally { loading.value = false }
}
async function act(row, action) {
  let remark = ''
  if (action === 'reject') {
    const r = await ElMessageBox.prompt('请填写拒绝原因（将通知申请人）', '拒绝申请', { type: 'warning' })
    remark = r.value || '部门不同意'
  } else {
    await ElMessageBox.confirm(`确认通过 ${row.applicant_name} 的${row.type_name}（${row.asset_name}）？通过后将转资产管理员审核。`, '部门审批', { type: 'info' })
  }
  const path = row.type === 'borrow' ? 'borrow' : 'transfer'
  await http.put(`/portal/approvals/${path}/${row.id}`, { action, remark })
  ElMessage.success(action === 'approve' ? '已通过，已转资产管理员' : '已拒绝')
  load()
}
onMounted(load)
</script>
