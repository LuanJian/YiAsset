<template>
  <div class="page-card">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="名称/编号/品牌/型号/SN" style="width: 210px" clearable @keyup.enter="load(1)" />
      <el-select v-model="query.status" placeholder="状态" style="width: 130px" clearable>
        <el-option v-for="(t, k) in ASSET_STATUS" :key="k" :label="t" :value="k" />
      </el-select>
      <el-select v-model="query.category_id" placeholder="分类" style="width: 150px" clearable>
        <el-option v-for="c in flatCats" :key="c.id" :label="c.label" :value="c.id" />
      </el-select>
      <el-select v-model="query.area_id" placeholder="存放区域" style="width: 150px" clearable>
        <el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" />
      </el-select>
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <div class="spacer" />
      <template v-if="auth.hasPerm('asset:io')">
        <el-button @click="downloadTemplate"><el-icon><Download /></el-icon>导入模板</el-button>
        <el-upload :show-file-list="false" accept=".xlsx" :auto-upload="false" :on-change="onImportFile">
          <el-button type="success" plain><el-icon><Upload /></el-icon>Excel 导入</el-button>
        </el-upload>
        <el-button type="success" plain @click="exportExcel"><el-icon><Download /></el-icon>导出 Excel</el-button>
      </template>
      <el-button v-if="auth.hasPerm('asset:tag')" :disabled="!selection.length" @click="openTags">
        <el-icon><Postcard /></el-icon>二维码标签（{{ selection.length }}）
      </el-button>
      <el-button v-if="auth.hasPerm('asset:create')" type="primary" @click="openAdd"><el-icon><Plus /></el-icon>新增资产</el-button>
    </div>

    <el-table :data="list" v-loading="loading" @selection-change="(s) => (selection = s)">
      <template #empty>
        <el-empty :description="query.keyword || query.status || query.category_id || query.area_id ? '没有符合条件的记录，试试清空筛选条件' : '还没有资产，点右上角「新增资产」开始登记'" :image-size="80" />
      </template>
      <el-table-column type="selection" width="42" />
      <el-table-column prop="asset_no" label="资产编号" width="100" />
      <el-table-column prop="name" label="名称" min-width="120" show-overflow-tooltip />
      <el-table-column prop="category_name" label="分类" width="92" />
      <el-table-column label="品牌 / 型号" min-width="110" show-overflow-tooltip v-if="!bp.mobile">
        <template #default="{ row }">{{ [row.brand, row.model_spec].filter(Boolean).join(' / ') || '-' }}</template>
      </el-table-column>
      <el-table-column label="状态" width="92">
        <template #default="{ row }">
          <StatusTag :value="row.status" :text-map="ASSET_STATUS" :tag-map="ASSET_STATUS_TAG" />
        </template>
      </el-table-column>
      <el-table-column prop="owner_name" label="使用人" width="84" show-overflow-tooltip>
        <template #default="{ row }">{{ row.owner_name || '-' }}</template>
      </el-table-column>
      <el-table-column prop="dept_name" label="部门" width="80" show-overflow-tooltip v-if="!bp.narrow">
        <template #default="{ row }">{{ row.dept_name || '-' }}</template>
      </el-table-column>
      <el-table-column prop="area_name" label="存放区域" width="102"  show-overflow-tooltip/>
      <el-table-column prop="price" label="单价" width="90" v-if="!bp.mobile">
        <template #default="{ row }">{{ row.price != null ? '￥' + row.price : '-' }}</template>
      </el-table-column>
      <el-table-column label="净值" width="90" v-if="!bp.narrow">
        <template #default="{ row }">
          <span v-if="row.depreciation && row.price">￥{{ row.depreciation.net_value }}</span>
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="234" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-button size="small" type="primary" plain @click="openDetail(row)">详情</el-button>
            <el-button v-if="auth.hasPerm('asset:update')" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button v-if="auth.hasPerm('asset:tag')" size="small" @click="printTags([row])">标签</el-button>
            <el-button v-if="auth.hasPerm('asset:delete')" size="small" type="danger" plain @click="del(row)">删除</el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <!-- 新增/编辑 -->
    <el-dialog v-model="dialog" :title="form.id ? '编辑资产' : '新增资产'" class="dlg-lg">
      <el-form :model="form" label-width="90px">
        <el-form-item label="资产名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="分类">
          <el-tree-select v-model="form.category_id" :data="catTree" check-strictly style="width: 100%" />
        </el-form-item>
        <el-row>
          <el-col :span="12"><el-form-item label="品牌"><el-input v-model="form.brand" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="型号"><el-input v-model="form.model_spec" /></el-form-item></el-col>
        </el-row>
        <el-row>
          <el-col :span="12"><el-form-item label="序列号"><el-input v-model="form.sn" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="单价(元)"><el-input-number v-model="form.price" :min="0" :precision="2" style="width: 100%" /></el-form-item></el-col>
        </el-row>
        <el-row>
          <el-col :span="12"><el-form-item label="采购日期"><el-date-picker v-model="form.purchase_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="供应商"><el-input v-model="form.supplier" /></el-form-item></el-col>
        </el-row>
        <el-form-item v-if="!form.id" label="存放区域">
          <el-select v-model="form.area_id" style="width: 100%"><el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" /></el-select>
        </el-form-item>
        <el-row>
          <el-col :span="12"><el-form-item label="折旧年限"><el-input-number v-model="form.depreciation_years" :min="1" :max="50" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="残值率"><el-input-number v-model="form.residual_rate" :min="0" :max="0.5" :step="0.01" :precision="2" style="width: 100%" /></el-form-item></el-col>
        </el-row>
        <el-form-item label="保修截止">
          <el-date-picker v-model="form.warranty_until" type="date" value-format="YYYY-MM-DD" style="width: 100%" placeholder="选填，到期前 30 天自动提醒" />
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <!-- 详情抽屉 -->
    <el-drawer v-model="detailVisible" title="资产详情" size="480px">
      <template v-if="detail">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="资产编号" :span="2">{{ detail.asset_no }}</el-descriptions-item>
          <el-descriptions-item label="名称">{{ detail.name }}</el-descriptions-item>
          <el-descriptions-item label="分类">{{ detail.category_name }}</el-descriptions-item>
          <el-descriptions-item label="品牌">{{ detail.brand || '-' }}</el-descriptions-item>
          <el-descriptions-item label="型号">{{ detail.model_spec || '-' }}</el-descriptions-item>
          <el-descriptions-item label="序列号">{{ detail.sn || '-' }}</el-descriptions-item>
          <el-descriptions-item label="单价">{{ detail.price != null ? '￥' + detail.price : '-' }}</el-descriptions-item>
          <el-descriptions-item label="采购日期">{{ detail.purchase_date || '-' }}</el-descriptions-item>
          <el-descriptions-item label="供应商">{{ detail.supplier || '-' }}</el-descriptions-item>
          <el-descriptions-item label="状态"><StatusTag :value="detail.status" :text-map="ASSET_STATUS" :tag-map="ASSET_STATUS_TAG" /></el-descriptions-item>
          <el-descriptions-item label="使用人">{{ detail.owner_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="部门">{{ detail.dept_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="存放区域">{{ detail.area_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="备注" :span="2">{{ detail.remark || '-' }}</el-descriptions-item>
        </el-descriptions>
        <template v-if="detail.depreciation && detail.price">
          <h4 style="margin: 16px 0 8px">折旧信息（年限平均法）</h4>
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="折旧年限">{{ detail.depreciation_years || 5 }} 年</el-descriptions-item>
            <el-descriptions-item label="残值率">{{ ((detail.residual_rate ?? 0.05) * 100).toFixed(0) }}%</el-descriptions-item>
            <el-descriptions-item label="已提月数">{{ detail.depreciation.months }} 月</el-descriptions-item>
            <el-descriptions-item label="月折旧">￥{{ detail.depreciation.monthly }}</el-descriptions-item>
            <el-descriptions-item label="保修截止" :span="2">
              <template v-if="detail.warranty_until">
                {{ detail.warranty_until }}
                <el-tag v-if="daysLeft(detail.warranty_until) < 0" size="small" type="info">已过保</el-tag>
                <el-tag v-else-if="daysLeft(detail.warranty_until) <= 30" size="small" type="warning">{{ daysLeft(detail.warranty_until) }} 天后到期</el-tag>
              </template>
              <span v-else>-</span>
            </el-descriptions-item>
            <el-descriptions-item label="累计折旧">￥{{ detail.depreciation.accumulated }}</el-descriptions-item>
            <el-descriptions-item label="当前净值">￥{{ detail.depreciation.net_value }}</el-descriptions-item>
          </el-descriptions>
        </template>
        <h4 style="margin: 16px 0 8px">资产附件（照片 / 发票 / 文档）</h4>
        <div v-if="auth.hasPerm('asset:update')" style="margin-bottom: 10px">
          <el-upload :show-file-list="false" :auto-upload="false" :on-change="onAttachUpload"
            accept="image/*,.pdf,.doc,.docx,.xls,.xlsx,.zip">
            <el-button size="small" type="primary" plain><el-icon><Upload /></el-icon>上传附件</el-button>
          </el-upload>
        </div>
        <div class="attach-grid">
          <div v-for="t in attachments" :key="t.id" class="attach-item">
            <el-image v-if="t.mime.startsWith('image/')" :src="t.file_path" :preview-src-list="[t.file_path]"
              fit="cover" class="attach-img" preview-teleported />
            <a v-else :href="t.file_path" target="_blank" class="attach-file">
              <el-icon :size="26"><Document /></el-icon>
              <span class="attach-name">{{ t.file_name }}</span>
            </a>
            <div class="attach-meta">
              <span class="muted">{{ (t.file_size / 1024).toFixed(0) }}KB · {{ t.uploader_name }}</span>
              <el-button v-if="auth.hasPerm('asset:update')" link type="danger" size="small" @click="delAttach(t)">删除</el-button>
            </div>
          </div>
          <el-empty v-if="!attachments.length" description="暂无附件，可在详情页上传照片、发票或文档留痕" :image-size="50" />
        </div>
        <h4 style="margin: 16px 0 8px">全生命周期流转记录</h4>
        <el-timeline>
          <el-timeline-item v-for="f in detail.flows" :key="f.id" :timestamp="f.created_at"
            :type="({ success: 'success', danger: 'danger', info: 'info' })[({ 入库: 'success', 报废: 'danger', 转报废: 'danger', 领用发放: 'success', '归还验收入库': 'success' })[f.action] || 'primary']">
            <b>{{ f.action }}</b> · {{ f.operator_name }}
            <div class="muted">{{ f.detail }}</div>
          </el-timeline-item>
        </el-timeline>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import { useAuthStore } from '../../stores/auth'
import { ASSET_STATUS, ASSET_STATUS_TAG } from '../../utils/status'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const auth = useAuthStore()
const list = ref([])
const total = ref(0)
const loading = ref(false)
const selection = ref([])
const areas = ref([])
const catTree = ref([])
const flatCats = ref([])
const dialog = ref(false)
const detailVisible = ref(false)
const detail = ref(null)
const attachments = ref([])
const query = reactive({ keyword: '', status: null, category_id: null, area_id: null, page: 1, page_size: 30 })
const form = reactive({ id: null, name: '', category_id: null, brand: '', model_spec: '', sn: '', price: 0, purchase_date: '', supplier: '', area_id: null, remark: '', depreciation_years: 5, residual_rate: 0.05, depreciation_start: '', warranty_until: '' })

const daysLeft = (d) => Math.ceil((new Date(`${d}T23:59:59`) - Date.now()) / 86400000)

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/assets', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
async function loadMeta() {
  areas.value = await http.get('/sys/areas')
  catTree.value = await http.get('/sys/categories')
  flatCats.value = []
  const walk = (nodes, prefix) => { for (const n of nodes) { flatCats.value.push({ id: n.id, label: prefix + n.name }); walk(n.children || [], prefix + n.name + ' / ') } }
  walk(catTree.value, '')
}
function openAdd() {
  Object.assign(form, { id: null, name: '', category_id: null, brand: '', model_spec: '', sn: '', price: 0, purchase_date: '', supplier: '', area_id: null, remark: '', depreciation_years: 5, residual_rate: 0.05, depreciation_start: '', warranty_until: '' })
  dialog.value = true
}
function openEdit(row) {
  Object.assign(form, { id: row.id, name: row.name, category_id: row.category_id, brand: row.brand, model_spec: row.model_spec, sn: row.sn, price: row.price, purchase_date: row.purchase_date, supplier: row.supplier, area_id: row.area_id, remark: row.remark, depreciation_years: row.depreciation_years || 5, residual_rate: row.residual_rate ?? 0.05, depreciation_start: row.depreciation_start, warranty_until: row.warranty_until })
  dialog.value = true
}
async function save() {
  if (!form.name || !form.category_id) return ElMessage.warning('名称与分类必填')
  if (form.id) await http.put(`/assets/${form.id}`, form)
  else await http.post('/assets', form)
  ElMessage.success('保存成功')
  dialog.value = false
  load()
}
async function openDetail(row) {
  detail.value = await http.get(`/assets/${row.id}`)
  detailVisible.value = true
  attachments.value = await http.get(`/assets/${row.id}/attachments`)
}
async function onAttachUpload(file) {
  const fd = new FormData()
  fd.append('file', file.raw)
  try {
    await http.post(`/assets/${detail.value.id}/attachments`, fd, { headers: { 'Content-Type': 'multipart/form-data' } })
    ElMessage.success('附件已上传')
    attachments.value = await http.get(`/assets/${detail.value.id}/attachments`)
  } catch { /* 拦截器已提示 */ }
}
async function delAttach(t) {
  await ElMessageBox.confirm(`确认删除附件「${t.file_name}」？删除后无法恢复。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/assets/attachments/${t.id}`)
  attachments.value = await http.get(`/assets/${detail.value.id}/attachments`)
}
async function del(row) {
  await ElMessageBox.confirm(
    `确认删除资产「${row.name}（${row.asset_no}）」？删除后无法恢复，关联的流转记录也会一并删除。`,
    '删除确认',
    { type: 'warning', confirmButtonText: '确认删除' }
  )
  await http.delete(`/assets/${row.id}`)
  ElMessage.success('已删除')
  load()
}
async function exportExcel() {
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) if (v && k !== 'page' && k !== 'page_size') params.set(k, v)
  const blob = await http.get(`/assets/export?${params.toString()}`, { responseType: 'blob' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '资产台账.xlsx'
  a.click()
  URL.revokeObjectURL(url)
}
async function downloadTemplate() {
  const blob = await http.get('/assets/import-template', { responseType: 'blob' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '资产导入模板.xlsx'
  a.click()
  URL.revokeObjectURL(url)
}
async function onImportFile(file) {
  const fd = new FormData()
  fd.append('file', file.raw)
  const result = await http.post('/assets/import', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
  const errHtml = result.errors.length
    ? `<br><br><div style="color:#f56c6c">${result.errors.map(esc).join('<br>')}</div>`
    : ''
  ElMessageBox.alert(`成功导入 ${result.success} 条${errHtml}`, '导入结果', { dangerouslyUseHTMLString: true })
  load()
}
function openTags() { printTags(selection.value) }
function printTags(rows) {
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
  http.get('/assets/qrcode', { params: { ids: rows.map((r) => r.id).join(',') } }).then((data) => {
    const cells = data.map((d) => `
      <div class="tag">
        <div class="tag-name">${esc(d.name)}</div>
        <img src="${d.qr}" />
        <div class="tag-no">${esc(d.asset_no)}</div>
        <div class="tag-area">${esc(d.area_name || '')}</div>
      </div>`).join('')
    const w = window.open('', '_blank')
    w.document.write(`<html><head><title>资产二维码标签</title><style>
      body { font-family: 'PingFang SC', sans-serif; margin: 12px; }
      .tag { display: inline-block; width: 200px; border: 1px dashed #999; border-radius: 6px; padding: 8px; margin: 6px; text-align: center; page-break-inside: avoid; }
      .tag img { width: 120px; height: 120px; }
      .tag-name { font-size: 14px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .tag-no { font-size: 13px; letter-spacing: 1px; }
      .tag-area { font-size: 11px; color: #888; }
    </style></head><body>${cells}<script>window.onload=()=>window.print()<\/script></body></html>`)
    w.document.close()
  })
}
onMounted(() => { load(); loadMeta() })
</script>

<style scoped>
.attach-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
.attach-item { border: 1px solid #ebeef5; border-radius: 6px; padding: 8px; }
.attach-img { width: 100%; height: 110px; border-radius: 4px; }
.attach-file { display: flex; flex-direction: column; align-items: center; gap: 4px; height: 110px; justify-content: center; color: #409eff; }
.attach-name { font-size: var(--ams-fs-sm); max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.attach-meta { display: flex; justify-content: space-between; align-items: center; margin-top: 4px; }
</style>
