<template>
  <div class="page-card">
    <div class="toolbar">
      <el-radio-group v-model="query.approve_status" @change="load(1)">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="pending">待审批</el-radio-button>
        <el-radio-button value="approved">已通过</el-radio-button>
        <el-radio-button value="rejected">已拒绝</el-radio-button>
      </el-radio-group>
      <el-input v-model="query.keyword" placeholder="资产/原因" style="width: 200px" clearable @keyup.enter="load(1)" />
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <div class="spacer" />
      <el-button v-if="auth.hasPerm('scrap:manage')" type="danger" plain @click="openScrap"><el-icon><Delete /></el-icon>报废申请</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <template #empty>
        <el-empty :description="query.keyword || query.approve_status ? '没有符合条件的记录，试试清空筛选条件' : '还没有报废申请，资产管理员提交后会显示在这里'" :image-size="80" />
      </template>
      <el-table-column prop="asset_no" label="资产编号" width="100" />
      <el-table-column prop="asset_name" label="资产名称" min-width="125" show-overflow-tooltip />
      <el-table-column label="处置方式" width="80">
        <template #default="{ row }"><el-tag size="small">{{ row.disposal_type || '报废' }}</el-tag></template>
      </el-table-column>
      <el-table-column prop="reason" label="报废原因" min-width="130" show-overflow-tooltip />
      <el-table-column label="审批状态" width="84">
        <template #default="{ row }">
          <StatusTag :value="row.approve_status" :text-map="APPROVE_STATUS" :tag-map="APPROVE_STATUS_TAG" />
        </template>
      </el-table-column>
      <el-table-column label="处置收入" width="80">
        <template #default="{ row }">{{ row.disposal_income != null ? '￥' + row.disposal_income : '-' }}</template>
      </el-table-column>
      <el-table-column prop="operator_name" label="申请人" width="90"  show-overflow-tooltip/>
      <el-table-column prop="approver_name" label="审批人" width="90" show-overflow-tooltip>
        <template #default="{ row }">{{ row.approver_name || '-' }}</template>
      </el-table-column>
      <el-table-column prop="approve_remark" label="审批意见" width="85" show-overflow-tooltip v-if="!bp.mobile" />
      <el-table-column prop="scrap_date" label="申请时间" width="165" v-if="!bp.mobile" />
      <el-table-column v-if="auth.hasPerm('scrap:approve')" label="操作" width="125" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip content="仅「待审批」报废单可操作" :disabled="row.approve_status === 'pending'" placement="top">
              <span><el-button size="small" type="primary" plain :disabled="row.approve_status !== 'pending'" @click="openApprove(row)">通过</el-button></span>
            </el-tooltip>
            <el-tooltip content="仅「待审批」报废单可操作" :disabled="row.approve_status === 'pending'" placement="top">
              <span><el-button size="small" type="danger" plain :disabled="row.approve_status !== 'pending'" @click="actReject(row)">拒绝</el-button></span>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="dialog" title="报废申请" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="选择资产">
          <el-select v-model="form.asset_id" filterable style="width: 100%" placeholder="仅可选在库/在用资产">
            <el-option v-for="a in assetOptions" :key="a.id" :value="a.id"
              :label="`${a.asset_no} ${a.name}（${ASSET_STATUS[a.status]}）`" />
          </el-select>
        </el-form-item>
        <el-form-item label="处置方式">
          <el-radio-group v-model="form.disposal_type">
            <el-radio v-for="t in DISPOSAL_TYPE" :key="t" :value="t">{{ t }}</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="报废原因">
          <el-input v-model="form.reason" type="textarea" :rows="3" placeholder="如：设备老化无法使用、损坏无法修复等" />
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">提交申请</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="approveDialog" title="报废审批" class="dlg-md">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ approving?.asset_name }}（{{ approving?.asset_no }}）</el-form-item>
        <el-form-item label="处置方式">{{ approving?.disposal_type || '报废' }}</el-form-item>
        <el-form-item label="处置收入">
          <el-input-number v-model="approveIncome" :min="0" :precision="2" style="width: 100%" placeholder="出售/置换时可登记" />
        </el-form-item>
        <el-form-item label="审批意见"><el-input v-model="approveRemark" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <el-alert type="warning" :closable="false" title="通过后资产将销账为已报废并清空使用人，不可恢复！" style="margin-bottom: 12px" />
      <template #footer>
        <el-button @click="approveDialog = false">取消</el-button>
        <el-button type="danger" @click="doApprove">确认通过</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import { useAuthStore } from '../../stores/auth'
import { ASSET_STATUS, DISPOSAL_TYPE, APPROVE_STATUS, APPROVE_STATUS_TAG } from '../../utils/status'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const auth = useAuthStore()
const list = ref([])
const total = ref(0)
const loading = ref(false)
const keyword = ref('')
const dialog = ref(false)
const assetOptions = ref([])
const form = reactive({ asset_id: null, reason: '', disposal_type: '报废', remark: '' })
const approveDialog = ref(false)
const approving = ref(null)
const approveIncome = ref(0)
const approveRemark = ref('')
const query = reactive({ keyword: '', approve_status: '', page: 1, page_size: 30 })

async function load(p) {
  if (p) query.page = p
  loading.value = true
  try {
    const data = await http.get('/scraps', { params: { ...query, keyword: keyword.value || undefined } })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
async function openScrap() {
  Object.assign(form, { asset_id: null, reason: '', disposal_type: '报废', remark: '' })
  assetOptions.value = (await http.get('/assets/options')).filter((a) => a.status !== 'scrapped' && a.status !== 'scrap_pending')
  dialog.value = true
}
async function save() {
  if (!form.asset_id || !form.reason) return ElMessage.warning('请选择资产并填写报废原因')
  await http.post('/scraps', form)
  ElMessage.success('报废申请已提交，等待审批')
  dialog.value = false
  load()
}
function openApprove(row) {
  approving.value = row
  approveIncome.value = 0
  approveRemark.value = ''
  approveDialog.value = true
}
async function doApprove() {
  await http.put(`/scraps/${approving.value.id}/approve`, { disposal_income: approveIncome.value, approve_remark: approveRemark.value || '同意' })
  ElMessage.success('审批通过，资产已销账')
  approveDialog.value = false
  load()
}
async function actReject(row) {
  const { value } = await ElMessageBox.prompt('请填写拒绝原因（将通知申请人）', '报废审批拒绝', { type: 'warning' })
  await http.put(`/scraps/${row.id}/reject`, { approve_remark: value || '不同意' })
  ElMessage.success('已拒绝，资产恢复原状态')
  load()
}
onMounted(load)
</script>
