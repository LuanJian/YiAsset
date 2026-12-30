<template>
  <div class="page-card">
    <div class="toolbar">
      <el-radio-group v-model="query.status" @change="load(1)">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button v-for="(t, k) in BORROW_STATUS" :key="k" :value="k">{{ t }}</el-radio-button>
      </el-radio-group>
      <el-input v-model="query.keyword" placeholder="单号/资产/申请人" style="width: 200px" clearable @keyup.enter="load(1)" />
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <template #empty>
        <el-empty :description="query.status || query.keyword ? '没有符合条件的记录，试试清空筛选条件' : '还没有领用申请，员工在门户提交后会显示在这里'" :image-size="80" />
      </template>
      <el-table-column prop="apply_no" label="申请单号" width="128" />
      <el-table-column label="资产" min-width="110" show-overflow-tooltip>
        <template #default="{ row }">{{ row.asset_name }}<span class="muted">（{{ row.asset_no }}）</span></template>
      </el-table-column>
      <el-table-column prop="applicant_name" label="申请人" width="84"  show-overflow-tooltip/>
      <el-table-column prop="dept_name" label="部门" width="78"  show-overflow-tooltip/>
      <el-table-column prop="reason" label="申请原因" min-width="110" show-overflow-tooltip v-if="!bp.narrow"/>
      <el-table-column label="预计归还" width="180">
        <template #default="{ row }">
          <span>{{ row.expect_return_date || '-' }}</span>
          <el-tag v-if="row.overdue_days" size="small" type="danger" style="margin-left: 4px">逾期 {{ row.overdue_days }} 天</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="82">
        <template #default="{ row }"><StatusTag :value="row.status" :text-map="BORROW_STATUS" :tag-map="BORROW_STATUS_TAG" /></template>
      </el-table-column>
      <el-table-column prop="approve_remark" label="审批意见" width="100" show-overflow-tooltip v-if="!bp.narrow"/>
      <el-table-column label="部门审批" width="116" show-overflow-tooltip>
        <template #default="{ row }">
          <el-tag v-if="row.current_stage === 'dept' && row.status === 'pending'" size="small" type="warning">待部门审批</el-tag>
          <span v-else-if="row.dept_approver_name" class="muted">{{ row.dept_approver_name }}：{{ row.dept_approve_remark || '已批' }}</span>
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="申请时间" width="165"  v-if="!bp.mobile"/>
      <el-table-column label="操作" width="176" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip :content="actTip(row)" :disabled="canAct(row)" placement="top">
              <span><el-button size="small" type="primary" plain :disabled="!canAct(row)" @click="act(row, 'approve')">通过</el-button></span>
            </el-tooltip>
            <el-tooltip :content="actTip(row)" :disabled="canAct(row)" placement="top">
              <span><el-button size="small" type="danger" plain :disabled="!canAct(row)" @click="act(row, 'reject')">拒绝</el-button></span>
            </el-tooltip>
            <el-tooltip content="仅「已批待发放」单据可发放" :disabled="row.status === 'approved'" placement="top">
              <span><el-button size="small" :disabled="row.status !== 'approved'" @click="openIssue(row)">发放</el-button></span>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="actDialog" :title="actType === 'approve' ? '审批通过' : '审批拒绝'" class="dlg-lg">
      <el-form label-width="90px">
        <el-form-item label="审批意见"><el-input v-model="remark" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="actDialog = false">取消</el-button>
        <el-button type="primary" @click="doAct">{{ actType === 'approve' ? '确认通过' : '确认拒绝' }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="issueDialog" title="资产发放" class="dlg-sm">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ issuing?.asset_name }}（{{ issuing?.asset_no }}）</el-form-item>
        <el-form-item label="发放给">{{ issuing?.applicant_name }}（{{ issuing?.dept_name }}）</el-form-item>
        <el-form-item label="发放区域">
          <el-select v-model="issueArea" style="width: 100%" clearable placeholder="默认为资产当前区域">
            <el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="issueDialog = false">取消</el-button>
        <el-button type="primary" @click="doIssue">确认发放</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import { BORROW_STATUS, BORROW_STATUS_TAG } from '../../utils/status'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const areas = ref([])
const actDialog = ref(false)
const actType = ref('approve')
const actRow = ref(null)
const remark = ref('')
const issueDialog = ref(false)
const issuing = ref(null)
const issueArea = ref(null)
const query = reactive({ status: '', keyword: '', page: 1, page_size: 30 })

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/borrows', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
function act(row, type) {
  actRow.value = row
  actType.value = type
  remark.value = ''
  actDialog.value = true
}
/** 审批按钮可用条件 + tooltip 说明（规范 §3.2：状态类按钮用 disabled 不隐藏） */
function canAct(row) {
  return row.status === 'pending' && row.current_stage === 'admin'
}
function actTip(row) {
  if (row.status === 'pending' && row.current_stage === 'dept') return '待部门负责人审批，通过后才转资产管理员'
  if (row.status !== 'pending') return '该单据已处理，无需审批'
  return ''
}
async function doAct() {
  await http.put(`/borrows/${actRow.value.id}/${actType.value}`, { approve_remark: remark.value || (actType.value === 'approve' ? '同意' : '不同意') })
  ElMessage.success(actType.value === 'approve' ? '已通过' : '已拒绝')
  actDialog.value = false
  load()
}
async function openIssue(row) {
  issuing.value = row
  issueArea.value = null
  issueDialog.value = true
}
async function doIssue() {
  await ElMessageBox.confirm(`确认将「${issuing.value.asset_name}」发放给 ${issuing.value.applicant_name}？`, '发放确认', { type: 'info' })
  await http.put(`/borrows/${issuing.value.id}/issue`, { area_id: issueArea.value })
  ElMessage.success('发放成功，资产已转入用状态')
  issueDialog.value = false
  load()
}
onMounted(async () => { load(); areas.value = await http.get('/sys/areas') })
</script>
