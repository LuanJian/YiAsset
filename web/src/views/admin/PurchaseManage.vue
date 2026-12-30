<template>
  <div class="page-card">
    <div class="toolbar">
      <el-radio-group v-model="query.status" @change="load(1)">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button v-for="(t, k) in PURCHASE_STATUS" :key="k" :value="k">{{ t }}</el-radio-button>
      </el-radio-group>
      <el-input v-model="query.keyword" placeholder="单号/名称/供应商" style="width: 200px" clearable @keyup.enter="load(1)" />
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <div class="spacer" />
      <el-button type="primary" @click="openApply"><el-icon><Plus /></el-icon>采购申请</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <template #empty>
        <el-empty :description="query.status || query.keyword ? '没有符合条件的记录，试试清空筛选条件' : '还没有采购申请，点右上角「采购申请」发起'" :image-size="80" />
      </template>
      <el-table-column prop="order_no" label="采购单号" width="126" />
      <el-table-column prop="asset_name" label="资产名称" min-width="100" show-overflow-tooltip />
      <el-table-column prop="category_name" label="分类" width="86" />
      <el-table-column label="数量 / 单价" width="100">
        <template #default="{ row }">{{ row.quantity }} × ￥{{ row.unit_price ?? '-' }}</template>
      </el-table-column>
      <el-table-column label="总金额" width="88">
        <template #default="{ row }"><b>{{ row.total_amount != null ? '￥' + row.total_amount : '-' }}</b></template>
      </el-table-column>
      <el-table-column prop="supplier" label="供应商" width="100" show-overflow-tooltip>
        <template #default="{ row }">{{ row.supplier || '-' }}</template>
      </el-table-column>
      <el-table-column prop="reason" label="采购理由" min-width="100" show-overflow-tooltip v-if="!bp.narrow"/>
      <el-table-column label="状态" width="80">
        <template #default="{ row }"><StatusTag :value="row.status" :text-map="PURCHASE_STATUS" :tag-map="PURCHASE_STATUS_TAG" /></template>
      </el-table-column>
      <el-table-column prop="applicant_name" label="申请人" width="82"  show-overflow-tooltip/>
      <el-table-column label="审批 / 验收" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">
          <div v-if="row.approver_name" class="muted">{{ row.approver_name }}：{{ row.approve_remark || '-' }}</div>
          <div v-if="row.receiver_name" class="muted">入库 {{ row.actual_qty }} 台 → {{ row.area_name }}</div>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="248" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <template v-if="auth.hasPerm('purchase:approve')">
              <el-tooltip content="仅「待审批」采购单可审批" :disabled="row.status === 'pending'" placement="top">
                <span><el-button size="small" type="primary" plain :disabled="row.status !== 'pending'" @click="act(row, 'approve')">通过</el-button></span>
              </el-tooltip>
              <el-tooltip content="仅「待审批」采购单可审批" :disabled="row.status === 'pending'" placement="top">
                <span><el-button size="small" type="danger" plain :disabled="row.status !== 'pending'" @click="act(row, 'reject')">拒绝</el-button></span>
              </el-tooltip>
            </template>
            <el-tooltip content="仅「待审批」采购单可撤回" :disabled="row.status === 'pending'" placement="top">
              <span><el-button size="small" :disabled="row.status !== 'pending'" @click="cancel(row)">撤回</el-button></span>
            </el-tooltip>
            <template v-if="auth.hasPerm('purchase:manage')">
              <el-tooltip content="仅「已批待验收」采购单可验收入库" :disabled="row.status === 'approved'" placement="top">
                <span><el-button size="small" type="primary" plain :disabled="row.status !== 'approved'" @click="openReceive(row)">验收入库</el-button></span>
              </el-tooltip>
            </template>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="applyDialog" title="采购申请" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="资产名称"><el-input v-model="form.asset_name" /></el-form-item>
        <el-form-item label="分类">
          <el-tree-select v-model="form.category_id" :data="catTree" check-strictly style="width: 100%" />
        </el-form-item>
        <el-row>
          <el-col :span="12"><el-form-item label="数量"><el-input-number v-model="form.quantity" :min="1" :max="200" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="单价(元)"><el-input-number v-model="form.unit_price" :min="0" :precision="2" style="width: 100%" /></el-form-item></el-col>
        </el-row>
        <el-row>
          <el-col :span="12"><el-form-item label="供应商"><el-input v-model="form.supplier" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="期望到货"><el-date-picker v-model="form.expect_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" /></el-form-item></el-col>
        </el-row>
        <el-form-item label="默认入库区">
          <el-select v-model="form.area_id" style="width: 100%" clearable><el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" /></el-select>
        </el-form-item>
        <el-form-item label="采购理由"><el-input v-model="form.reason" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="applyDialog = false">取消</el-button>
        <el-button type="primary" @click="submitApply">提交申请</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="receiveDialog" title="到货验收入库" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ receiving?.asset_name }}（申请 {{ receiving?.quantity }} 台）</el-form-item>
        <el-form-item label="实到数量"><el-input-number v-model="receiveForm.actual_qty" :min="1" :max="200" style="width: 100%" /></el-form-item>
        <el-form-item label="入库区域">
          <el-select v-model="receiveForm.area_id" style="width: 100%"><el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" /></el-select>
        </el-form-item>
        <el-row>
          <el-col :span="12"><el-form-item label="折旧年限"><el-input-number v-model="receiveForm.depreciation_years" :min="1" :max="50" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="残值率"><el-input-number v-model="receiveForm.residual_rate" :min="0" :max="0.5" :step="0.01" :precision="2" style="width: 100%" /></el-form-item></el-col>
        </el-row>
        <el-form-item label="验收说明"><el-input v-model="receiveForm.receive_remark" type="textarea" :rows="2" placeholder="核对实物与合同、外观检查情况等" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="receiveDialog = false">取消</el-button>
        <el-button type="primary" @click="doReceive">确认入库（批量建档）</el-button>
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
import { PURCHASE_STATUS, PURCHASE_STATUS_TAG } from '../../utils/status'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const auth = useAuthStore()
const list = ref([])
const total = ref(0)
const loading = ref(false)
const areas = ref([])
const catTree = ref([])
const applyDialog = ref(false)
const receiveDialog = ref(false)
const receiving = ref(null)
const form = reactive({ asset_name: '', category_id: null, quantity: 1, unit_price: 0, supplier: '', expect_date: '', area_id: null, reason: '' })
const receiveForm = reactive({ actual_qty: 1, area_id: null, depreciation_years: 4, residual_rate: 0.05, receive_remark: '' })
const query = reactive({ status: '', keyword: '', page: 1, page_size: 30 })

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/purchases', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
function openApply() {
  Object.assign(form, { asset_name: '', category_id: null, quantity: 1, unit_price: 0, supplier: '', expect_date: '', area_id: null, reason: '' })
  applyDialog.value = true
}
async function submitApply() {
  if (!form.asset_name || !form.category_id || !form.reason) return ElMessage.warning('名称、分类、理由必填')
  await http.post('/purchases', form)
  ElMessage.success('采购申请已提交，等待审批')
  applyDialog.value = false
  load(1)
}
function act(row, type) {
  ElMessageBox.prompt(type === 'approve' ? '审批意见' : '拒绝原因', type === 'approve' ? '采购审批通过' : '采购审批拒绝', {
    inputPlaceholder: type === 'approve' ? '同意' : '请填写拒绝原因'
  }).then(({ value }) => http.put(`/purchases/${row.id}/${type}`, { approve_remark: value || (type === 'approve' ? '同意' : '不同意') }))
    .then(() => { ElMessage.success('已处理'); load() })
    .catch(() => {})
}
async function cancel(row) {
  await ElMessageBox.confirm(`确认撤回采购单 ${row.order_no}？撤回后需重新提交申请才能再次审批。`, '撤回确认', { type: 'warning', confirmButtonText: '确认撤回' })
  await http.put(`/purchases/${row.id}/cancel`)
  ElMessage.success('已撤回')
  load()
}
function openReceive(row) {
  receiving.value = row
  Object.assign(receiveForm, { actual_qty: row.quantity, area_id: row.area_id, depreciation_years: 4, residual_rate: 0.05, receive_remark: '' })
  receiveDialog.value = true
}
async function doReceive() {
  if (!receiveForm.area_id) return ElMessage.warning('请选择入库区域')
  await ElMessageBox.confirm(`确认按 ${receiveForm.actual_qty} 台验收入库？将批量生成资产台账。`, '入库确认', { type: 'info' })
  const r = await http.put(`/purchases/${receiving.value.id}/receive`, receiveForm)
  ElMessage.success(`入库完成：${r.asset_nos.join('、')}`)
  receiveDialog.value = false
  load()
}
onMounted(async () => {
  load()
  const [ar, ct] = await Promise.all([http.get('/sys/areas'), http.get('/sys/categories')])
  areas.value = ar
  catTree.value = ct
})
</script>
