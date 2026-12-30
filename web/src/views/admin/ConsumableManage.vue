<template>
  <div class="page-card">
    <el-tabs v-model="tab">
      <el-tab-pane label="库存台账" name="stock">
        <div class="toolbar">
          <el-input v-model="query.keyword" placeholder="名称/类型/供应商" style="width: 200px" clearable @keyup.enter="load(1)" />
          <el-checkbox v-model="alarmOnly" label="只看库存告警" @change="load(1)" />
          <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
          <div class="spacer" />
          <el-button type="primary" @click="openEdit(null)"><el-icon><Plus /></el-icon>新增耗材</el-button>
        </div>
        <el-table :data="list" v-loading="loading">
          <template #empty>
            <el-empty :description="query.keyword || alarmOnly ? '没有符合条件的记录，试试清空筛选条件' : '还没有耗材，点右上角「新增耗材」开始登记'" :image-size="80" />
          </template>
          <el-table-column prop="name" label="耗材名称" min-width="150">
            <template #default="{ row }">
              <el-badge v-if="row.stock <= row.warn_stock" is-dot type="danger">
                <span>{{ row.name }}</span>
              </el-badge>
              <span v-else>{{ row.name }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="ctype" label="类型" width="90" />
          <el-table-column label="库存" width="100">
            <template #default="{ row }">
              <span :style="{ color: row.stock <= row.warn_stock ? '#f56c6c' : '', fontWeight: 600 }">{{ row.stock }}</span>
              <span class="muted"> {{ row.unit }}</span>
              <el-tag v-if="row.stock <= row.warn_stock" size="small" type="danger" style="margin-left: 6px">告警</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="warn_stock" label="告警阈值" width="88" />
          <el-table-column label="参考单价" width="88">
            <template #default="{ row }">{{ row.price != null ? '￥' + row.price : '-' }}</template>
          </el-table-column>
          <el-table-column label="近30天领用" width="95">
            <template #default="{ row }">{{ row.out_30d }} {{ row.unit }}</template>
          </el-table-column>
          <el-table-column prop="supplier" label="供应商" width="110" show-overflow-tooltip>
            <template #default="{ row }">{{ row.supplier || '-' }}</template>
          </el-table-column>
          <el-table-column label="操作" width="236" fixed="right">
            <template #default="{ row }">
              <div class="row-actions">
                <el-button size="small" type="primary" plain @click="openStock(row, 'in')">入库</el-button>
                <el-button size="small" @click="openStock(row, 'out')">发放</el-button>
                <el-button size="small" @click="openEdit(row)">编辑</el-button>
                <el-button size="small" type="danger" plain @click="del(row)">删除</el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>
        <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />
      </el-tab-pane>

      <el-tab-pane label="出入库记录" name="records">
        <div class="toolbar">
          <el-radio-group v-model="recQuery.type" @change="loadRecords(1)">
            <el-radio-button value="">全部</el-radio-button>
            <el-radio-button value="in">入库</el-radio-button>
            <el-radio-button value="out">发放/领用</el-radio-button>
          </el-radio-group>
          <el-input v-model="recQuery.keyword" placeholder="耗材/领用人/备注" style="width: 200px" clearable @keyup.enter="loadRecords(1)" />
          <el-button type="primary" @click="loadRecords(1)"><el-icon><Search /></el-icon>查询</el-button>
        </div>
        <el-table :data="records" v-loading="recLoading">
          <template #empty>
            <el-empty :description="recQuery.type || recQuery.keyword ? '没有符合条件的记录，试试清空筛选条件' : '暂无出入库记录，入库或发放后会自动记录'" :image-size="80" />
          </template>
          <el-table-column prop="created_at" label="时间" width="165" />
          <el-table-column label="类型" width="90">
            <template #default="{ row }">
              <StatusTag size="small" :value="row.type" :text-map="CONSUMABLE_RECORD_TYPE" :tag-map="CONSUMABLE_RECORD_TYPE_TAG" />            </template>
          </el-table-column>
          <el-table-column prop="consumable_name" label="耗材" min-width="130" />
          <el-table-column label="数量" width="90">
            <template #default="{ row }">{{ row.type === 'in' ? '+' : '-' }}{{ row.quantity }} {{ row.unit }}</template>
          </el-table-column>
          <el-table-column prop="applicant_name" label="领用人" width="84" show-overflow-tooltip>
            <template #default="{ row }">{{ row.applicant_name || '-' }}</template>
          </el-table-column>
          <el-table-column prop="dept_name" label="部门" width="80">
            <template #default="{ row }">{{ row.dept_name || '-' }}</template>
          </el-table-column>
          <el-table-column prop="operator_name" label="经办人" width="90" />
          <el-table-column prop="remark" label="备注" min-width="140" show-overflow-tooltip />
        </el-table>
        <TablePager v-model="recQuery.page" v-model:size="recQuery.page_size" :total="recTotal" @change="loadRecords" />
      </el-tab-pane>
    </el-tabs>

    <el-dialog v-model="editDialog" :title="form.id ? '编辑耗材' : '新增耗材'" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="耗材名称"><el-input v-model="form.name" /></el-form-item>
        <el-row>
          <el-col :span="12"><el-form-item label="类型">
            <el-select v-model="form.ctype" style="width: 100%">
              <el-option v-for="t in ['办公用品', '文具', '纸品', '电子耗材', '网络耗材', '清洁用品', '其他']" :key="t" :label="t" :value="t" />
            </el-select>
          </el-form-item></el-col>
          <el-col :span="12"><el-form-item label="单位">
            <el-select v-model="form.unit" style="width: 100%" filterable allow-create>
              <el-option v-for="u in ['个', '盒', '箱', '包', '根', '卷', '瓶']" :key="u" :label="u" :value="u" />
            </el-select>
          </el-form-item></el-col>
        </el-row>
        <el-row>
          <el-col :span="12"><el-form-item label="当前库存"><el-input-number v-model="form.stock" :min="0" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="告警阈值"><el-input-number v-model="form.warn_stock" :min="0" style="width: 100%" /></el-form-item></el-col>
        </el-row>
        <el-row>
          <el-col :span="12"><el-form-item label="参考单价"><el-input-number v-model="form.price" :min="0" :precision="2" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="供应商"><el-input v-model="form.supplier" /></el-form-item></el-col>
        </el-row>
        <el-form-item label="状态"><el-switch v-model="form.statusBool" active-text="启用" inactive-text="停用" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editDialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="stockDialog" :title="stockType === 'in' ? '耗材入库' : '耗材发放'" class="dlg-sm">
      <el-form label-width="100px">
        <el-form-item label="耗材">{{ stockRow?.name }}（当前 {{ stockRow?.stock }} {{ stockRow?.unit }}）</el-form-item>
        <el-form-item :label="stockType === 'in' ? '入库数量' : '发放数量'">
          <el-input-number v-model="stockForm.quantity" :min="1" style="width: 100%" />
        </el-form-item>
        <el-form-item v-if="stockType === 'out'" label="领用人">
          <el-select v-model="stockForm.applicant_id" filterable style="width: 100%" placeholder="不选则登记为本操作人领用">
            <el-option v-for="u in userOptions" :key="u.id" :label="`${u.real_name}（${u.dept_name || ''}）`" :value="u.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="stockForm.remark" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="stockDialog = false">取消</el-button>
        <el-button type="primary" @click="doStock">确认{{ stockType === 'in' ? '入库' : '发放' }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'
import { CONSUMABLE_RECORD_TYPE, CONSUMABLE_RECORD_TYPE_TAG } from '../../utils/status'

const tab = ref('stock')
const list = ref([])
const total = ref(0)
const loading = ref(false)
const alarmOnly = ref(false)
const query = reactive({ keyword: '', page: 1, page_size: 30 })
const editDialog = ref(false)
const form = reactive({ id: null, name: '', ctype: '办公用品', unit: '个', stock: 0, warn_stock: 10, price: 0, supplier: '', statusBool: true })
const stockDialog = ref(false)
const stockRow = ref(null)
const stockType = ref('in')
const stockForm = reactive({ quantity: 1, applicant_id: null, remark: '' })
const userOptions = ref([])
const records = ref([])
const recTotal = ref(0)
const recLoading = ref(false)
const recQuery = reactive({ type: '', keyword: '', page: 1, page_size: 30 })

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/consumables', { params: { ...query, alarm: alarmOnly.value ? '1' : undefined } })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
async function loadRecords(page) {
  if (page) recQuery.page = page
  recLoading.value = true
  try {
    const data = await http.get('/consumables/records', { params: recQuery })
    records.value = data.list
    recTotal.value = data.total
  } finally { recLoading.value = false }
}
function openEdit(row) {
  Object.assign(form, row
    ? { id: row.id, name: row.name, ctype: row.ctype, unit: row.unit, stock: row.stock, warn_stock: row.warn_stock, price: row.price, supplier: row.supplier, statusBool: !!row.status }
    : { id: null, name: '', ctype: '办公用品', unit: '个', stock: 0, warn_stock: 10, price: 0, supplier: '', statusBool: true })
  editDialog.value = true
}
async function save() {
  if (!form.name) return ElMessage.warning('请填写耗材名称')
  const body = { ...form, status: form.statusBool ? 1 : 0 }
  if (form.id) await http.put(`/consumables/${form.id}`, body)
  else await http.post('/consumables', body)
  ElMessage.success('保存成功')
  editDialog.value = false
  load()
}
function openStock(row, type) {
  stockRow.value = row
  stockType.value = type
  Object.assign(stockForm, { quantity: 1, applicant_id: null, remark: '' })
  if (type === 'out') http.get('/sys/users/options').then((d) => (userOptions.value = d))
  stockDialog.value = true
}
async function doStock() {
  if (stockType.value === 'out' && stockForm.quantity > stockRow.value.stock) {
    return ElMessage.error(`库存不足：当前仅 ${stockRow.value.stock} ${stockRow.value.unit}`)
  }
  await http.post(`/consumables/${stockRow.value.id}/stock`, { type: stockType.value, ...stockForm })
  ElMessage.success(stockType.value === 'in' ? '入库成功' : '发放成功')
  stockDialog.value = false
  load()
  if (tab.value === 'records') loadRecords()
}
async function del(row) {
  await ElMessageBox.confirm(`确认删除耗材「${row.name}」？删除后库存与出入库记录不再可见，无法恢复。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/consumables/${row.id}`)
  ElMessage.success('已删除')
  load()
}
onMounted(() => { load(); loadRecords() })
</script>
