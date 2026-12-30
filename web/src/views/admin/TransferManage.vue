<template>
  <div class="page-card">
    <div class="toolbar">
      <el-radio-group v-model="query.type" @change="load(1)">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="transfer">员工转移申请</el-radio-button>
        <el-radio-button value="allocate">管理员调拨记录</el-radio-button>
      </el-radio-group>
      <el-select v-model="query.status" placeholder="状态" style="width: 120px" clearable @change="load(1)">
        <el-option v-for="(t, k) in TRANSFER_STATUS" :key="k" :label="t" :value="k" />
      </el-select>
      <el-input v-model="query.keyword" placeholder="单号/资产/申请人" style="width: 190px" clearable @keyup.enter="load(1)" />
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <div class="spacer" />
      <el-button type="primary" @click="openAlloc"><el-icon><Sort /></el-icon>发起调拨</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <template #empty>
        <el-empty :description="query.type || query.status || query.keyword ? '没有符合条件的记录，试试清空筛选条件' : '还没有调拨或转移申请，发起后会显示在这里'" :image-size="80" />
      </template>
      <el-table-column prop="transfer_no" label="单号" width="128" />
      <el-table-column label="类型" width="90">
        <template #default="{ row }">
          <StatusTag size="small" :value="row.type" :text-map="TRANSFER_TYPE" :tag-map="TRANSFER_TYPE_TAG" />
        </template>
      </el-table-column>
      <el-table-column label="资产" min-width="110" show-overflow-tooltip>
        <template #default="{ row }">{{ row.asset_name }}<span class="muted">（{{ row.asset_no }}）</span></template>
      </el-table-column>
      <el-table-column prop="applicant_name" label="发起人" width="84"  show-overflow-tooltip/>
      <el-table-column prop="from_user_name" label="原使用人" width="84" show-overflow-tooltip>
        <template #default="{ row }">{{ row.from_user_name || '-' }}</template>
      </el-table-column>
      <el-table-column prop="to_user_name" label="新使用人" width="84" show-overflow-tooltip>
        <template #default="{ row }">{{ row.to_user_name || '-' }}</template>
      </el-table-column>
      <el-table-column label="存放位置" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.from_area_name || '-' }} → {{ row.to_area_name || '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="reason" label="原因" min-width="100" show-overflow-tooltip  v-if="!bp.narrow"/>
      <el-table-column label="状态" width="84">
        <template #default="{ row }"><StatusTag :value="row.status" :text-map="TRANSFER_STATUS" :tag-map="TRANSFER_STATUS_TAG" /></template>
      </el-table-column>
      <el-table-column prop="created_at" label="时间" width="165" />
      <el-table-column label="操作" width="178" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip :content="approveTip(row)" :disabled="canApprove(row)" placement="top">
              <span><el-button size="small" type="primary" plain :disabled="!canApprove(row)" @click="act(row, 'approve')">通过</el-button></span>
            </el-tooltip>
            <el-tooltip :content="approveTip(row)" :disabled="canApprove(row)" placement="top">
              <span><el-button size="small" type="danger" plain :disabled="!canApprove(row)" @click="act(row, 'reject')">拒绝</el-button></span>
            </el-tooltip>
            <el-tooltip :content="cancelTip(row)" :disabled="canCancel(row)" placement="top">
              <span><el-button size="small" :disabled="!canCancel(row)" @click="cancelAlloc(row)">撤销</el-button></span>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="actDialog" :title="actType === 'approve' ? '转移审批通过' : '转移审批拒绝'" class="dlg-lg">
      <el-form label-width="90px">
        <el-form-item label="审批意见"><el-input v-model="remark" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="actDialog = false">取消</el-button>
        <el-button type="primary" @click="doAct">{{ actType === 'approve' ? '确认通过' : '确认拒绝' }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="allocDialog" title="发起资产调拨" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="选择资产">
          <el-select v-model="alloc.asset_id" filterable style="width: 100%" placeholder="输入编号或名称搜索">
            <el-option v-for="a in assetOptions" :key="a.id" :value="a.id"
              :label="`${a.asset_no} ${a.name}（${ASSET_STATUS[a.status]}${a.owner_name ? ' / ' + a.owner_name : ''}）`" />
          </el-select>
        </el-form-item>
        <el-form-item label="新使用人">
          <el-select v-model="alloc.to_user_id" filterable clearable style="width: 100%" placeholder="可选，清空则不指定使用人">
            <el-option v-for="u in users" :key="u.id" :label="`${u.real_name}（${u.dept_name || ''}）`" :value="u.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="新部门">
          <el-tree-select v-model="alloc.to_dept_id" :data="deptTree" check-strictly clearable style="width: 100%" placeholder="默认跟随新使用人部门" />
        </el-form-item>
        <el-form-item label="新存放区域">
          <el-select v-model="alloc.to_area_id" style="width: 100%" clearable placeholder="可选">
            <el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="调拨原因"><el-input v-model="alloc.reason" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="allocDialog = false">取消</el-button>
        <el-button type="primary" @click="doAlloc">确认调拨（立即生效）</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import { TRANSFER_STATUS, TRANSFER_STATUS_TAG, TRANSFER_TYPE, TRANSFER_TYPE_TAG, ASSET_STATUS } from '../../utils/status'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const areas = ref([])
const users = ref([])
const deptTree = ref([])
const assetOptions = ref([])
const actDialog = ref(false)
const actType = ref('approve')
const actRow = ref(null)
const remark = ref('')
const allocDialog = ref(false)
const alloc = reactive({ asset_id: null, to_user_id: null, to_dept_id: null, to_area_id: null, reason: '' })
const query = reactive({ type: '', status: null, keyword: '', page: 1, page_size: 30 })

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/transfers', { params: query })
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
/** 操作列按钮可用条件与 tooltip 说明（规范 §3.2：状态类按钮恒显示 + disabled，不用 v-if） */
function canApprove(row) {
  return row.status === 'pending' && row.type === 'transfer'
}
function approveTip(row) {
  if (row.type === 'allocate') return '管理员调拨记录无需审批'
  if (row.status !== 'pending') return '该单据已处理，无需审批'
  return ''
}
function canCancel(row) {
  return row.status === 'pending_confirm' && row.type === 'allocate'
}
function cancelTip(row) {
  if (row.type === 'transfer') return '仅管理员调拨签收前可撤销'
  if (row.status === 'pending') return '调拨审批通过后进入签收环节'
  if (row.status !== 'pending_confirm') return '该单据已签收完成'
  return ''
}
async function doAct() {
  await http.put(`/transfers/${actRow.value.id}/${actType.value}`, { approve_remark: remark.value || (actType.value === 'approve' ? '同意' : '不同意') })
  ElMessage.success(actType.value === 'approve' ? '已通过，变更即时生效' : '已拒绝')
  actDialog.value = false
  load()
}
async function openAlloc() {
  Object.assign(alloc, { asset_id: null, to_user_id: null, to_dept_id: null, to_area_id: null, reason: '' })
  const all = await http.get('/assets/options')
  assetOptions.value = all.filter((a) => a.status !== 'scrapped' && a.status !== 'scrap_pending')
  allocDialog.value = true
}
async function doAlloc() {
  if (!alloc.asset_id) return ElMessage.warning('请选择资产')
  await http.post('/transfers', alloc)
  ElMessage.success(alloc.to_user_id ? '调拨已发起，等待接收人签收' : '调拨完成')
  allocDialog.value = false
  load()
}
async function cancelAlloc(row) {
  const { value } = await ElMessageBox.prompt('撤销后资产将恢复原使用人与位置，填写撤销原因：', '撤销调拨', {
    inputPlaceholder: '如：实物未交接', type: 'warning'
  })
  await http.put(`/transfers/${row.id}/cancel`, { cancel_remark: value || '接收前撤销' })
  ElMessage.success('已撤销，资产已恢复')
  load()
}
onMounted(async () => {
  load()
  const [ar, us, dp] = await Promise.all([http.get('/sys/areas'), http.get('/sys/users/options'), http.get('/sys/depts')])
  areas.value = ar
  users.value = us.list
  deptTree.value = dp
})
</script>
