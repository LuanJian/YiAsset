<template>
  <div class="page-card">
    <div class="toolbar">
      <el-radio-group v-model="query.status" @change="load(1)">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="in_progress">盘点中</el-radio-button>
        <el-radio-button value="completed">已完成</el-radio-button>
        <el-radio-button value="cancelled">已取消</el-radio-button>
      </el-radio-group>
      <el-input v-model="query.keyword" placeholder="任务号/名称" style="width: 180px" clearable @keyup.enter="load(1)" />
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <div class="spacer" />
      <el-button type="primary" @click="openCreate"><el-icon><Plus /></el-icon>创建盘点任务</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <template #empty>
        <el-empty :description="query.status || query.keyword ? '没有符合条件的记录，试试清空筛选条件' : '还没有盘点任务，点右上角「创建盘点任务」开始盘点'" :image-size="80" />
      </template>
      <el-table-column prop="task_no" label="任务号" width="130" />
      <el-table-column prop="name" label="任务名称" min-width="140"  show-overflow-tooltip/>
      <el-table-column label="范围" width="130">
        <template #default="{ row }">{{ scopeText(row) }}</template>
      </el-table-column>
      <el-table-column label="进度" min-width="180">
        <template #default="{ row }">
          <el-progress :percentage="row.total_count ? Math.round(((row.normal_count + row.abnormal_count) / row.total_count) * 100) : 0" />
          <div class="muted">已盘 {{ row.normal_count + row.abnormal_count }} / {{ row.total_count }}（异常 {{ row.abnormal_count }}）</div>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <StatusTag :value="row.status" :text-map="INV_TASK_STATUS" :tag-map="INV_TASK_STATUS_TAG" />
        </template>
      </el-table-column>
      <el-table-column prop="creator_name" label="创建人" width="90" />
      <el-table-column prop="created_at" label="创建时间" width="165" />
      <el-table-column label="操作" width="228" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-button size="small" type="primary" plain @click="openDetail(row)">盘点 / 详情</el-button>
            <el-tooltip content="仅「盘点中」任务可取消" :disabled="row.status === 'in_progress'" placement="top">
              <span><el-button size="small" type="danger" plain :disabled="row.status !== 'in_progress'" @click="cancel(row)">取消</el-button></span>
            </el-tooltip>
            <el-tooltip content="仅「已完成 / 已取消」任务可删除" :disabled="row.status === 'in_progress'" placement="top">
              <span><el-button size="small" type="danger" plain :disabled="row.status === 'in_progress'" @click="del(row)">删除</el-button></span>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="createDialog" title="创建盘点任务" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="任务名称"><el-input v-model="form.name" placeholder="如：2026 Q4 年度盘点" /></el-form-item>
        <el-form-item label="盘点范围">
          <el-radio-group v-model="form.scope">
            <el-radio value="all">全部资产</el-radio>
            <el-radio value="category">按分类</el-radio>
            <el-radio value="area">按区域</el-radio>
            <el-radio value="user">按使用人</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="form.scope === 'user'" label="使用人">
          <el-select v-model="form.user_id" filterable style="width: 100%">
            <el-option v-for="u in userOptions" :key="u.id" :label="`${u.real_name}（${u.dept_name || ''}）`" :value="u.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.scope === 'category'" label="选择分类">
          <el-tree-select v-model="form.category_id" :data="catTree" check-strictly style="width: 100%" />
        </el-form-item>
        <el-form-item v-if="form.scope === 'area'" label="选择区域">
          <el-select v-model="form.area_id" style="width: 100%"><el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" /></el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialog = false">取消</el-button>
        <el-button type="primary" @click="create">创建任务</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="`盘点执行 - ${current?.task_no || ''}`" size="760px">
      <template v-if="current">
        <el-descriptions :column="3" border size="small" style="margin-bottom: 12px">
          <el-descriptions-item label="任务">{{ current.name }}</el-descriptions-item>
          <el-descriptions-item label="总数">{{ current.total_count }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ { in_progress: '盘点中', completed: '已完成', cancelled: '已取消' }[current.status] }}</el-descriptions-item>
        </el-descriptions>
        <div v-if="current.status === 'in_progress'" class="scan-bar">
          <el-input ref="scanInput" v-model="scanNo" placeholder="扫码枪扫描资产二维码 / 手动输入资产编号后回车" size="large" clearable @keyup.enter="scanCheck">
            <template #prefix><el-icon><Postcard /></el-icon></template>
            <template #append>
              <el-button @click="scannerVisible = true"><el-icon><FullScreen /></el-icon>摄像头</el-button>
            </template>
          </el-input>
          <div class="muted" style="margin-top: 6px">扫码默认标记为「正常」；范围外资产会提示可登记盘盈；位置异常请用明细行按钮标记。摄像头扫码需 HTTPS 环境。</div>
        </div>
        <el-tabs v-model="detailTab">
          <el-tab-pane label="盘点明细" name="items">
            <div class="toolbar">
              <el-radio-group v-model="itemFilter" size="small" @change="filterItems">
                <el-radio-button value="">全部</el-radio-button>
                <el-radio-button v-for="(t, k) in INV_RESULT" :key="k" :value="k">{{ t }}</el-radio-button>
              </el-radio-group>
              <div class="spacer" />
              <el-button v-if="current.status === 'in_progress'" type="success" @click="complete">完成盘点</el-button>
              <el-button @click="exportResult"><el-icon><Download /></el-icon>导出结果</el-button>
            </div>
            <el-table :data="items" size="small" max-height="440">
              <template #empty>
                <el-empty :description="'该任务暂无盘点明细'" :image-size="80" />
              </template>
              <el-table-column prop="asset_no" label="资产编号" width="110" />
              <el-table-column prop="asset_name" label="名称" min-width="100" show-overflow-tooltip />
              <el-table-column prop="expected_area_name" label="预期区域" width="105" show-overflow-tooltip>
                <template #default="{ row }">{{ row.expected_area_name || '-' }}</template>
              </el-table-column>
              <el-table-column label="结果" width="90">
                <template #default="{ row }"><StatusTag size="small" :value="row.result" :text-map="INV_RESULT" :tag-map="INV_RESULT_TAG" /></template>
              </el-table-column>
              <el-table-column prop="remark" label="备注" min-width="100" show-overflow-tooltip />
          <el-table-column label="照片留痕" width="125">
            <template #default="{ row }">
              <div style="display: flex; align-items: center; gap: 6px">
                <el-image v-if="row.photo_path" :src="row.photo_path" :preview-src-list="[row.photo_path]"
                  preview-teleported fit="cover" style="width: 44px; height: 32px; border-radius: 4px" />
                <el-upload v-if="current.status === 'in_progress'" :show-file-list="false" accept="image/*"
                  :auto-upload="false" :on-change="(f) => uploadPhoto(row, f)">
                  <el-button size="small" type="primary" plain>{{ row.photo_path ? '重拍' : '拍照' }}</el-button>
                </el-upload>
              </div>
            </template>
          </el-table-column>
              <el-table-column label="操作" width="228" fixed="right">
                <template #default="{ row }">
                  <div class="row-actions">
                    <el-tooltip content="仅「盘点中」任务可标记" :disabled="current.status === 'in_progress'" placement="top">
                      <span><el-button size="small" type="primary" plain :disabled="current.status !== 'in_progress'" @click="mark(row, 'normal')">正常</el-button></span>
                    </el-tooltip>
                    <el-tooltip content="仅「盘点中」任务可标记" :disabled="current.status === 'in_progress'" placement="top">
                      <span><el-button size="small" :disabled="current.status !== 'in_progress'" @click="openAbnormal(row)">位置异常</el-button></span>
                    </el-tooltip>
                    <el-tooltip content="仅「盘点中」任务可标记" :disabled="current.status === 'in_progress'" placement="top">
                      <span><el-button size="small" type="danger" plain :disabled="current.status !== 'in_progress'" @click="mark(row, 'missing')">未找到</el-button></span>
                    </el-tooltip>
                  </div>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
          <el-tab-pane :label="`差异处理（${pendingDiffCount} 待处理）`" name="diffs">
            <div class="toolbar">
              <el-button size="small" @click="loadDiffs"><el-icon><Refresh /></el-icon>刷新</el-button>
              <span class="muted">盘点完成时，未找到与未处理的位置异常将自动生成差异单，可找回 / 转报废 / 关闭</span>
            </div>
            <el-table :data="diffs" size="small" max-height="440">
              <template #empty>
                <el-empty :description="'暂无差异记录，盘点结果为正常时不会生成差异单'" :image-size="80" />
              </template>
              <el-table-column label="类型" width="90">
                <template #default="{ row }"><StatusTag size="small" :value="row.diff_type" :text-map="DIFF_TYPE" :tag-map="DIFF_TYPE_TAG" /></template>
              </el-table-column>
              <el-table-column prop="asset_no" label="资产编号" width="110" />
              <el-table-column prop="asset_name" label="名称" min-width="100" show-overflow-tooltip />
              <el-table-column prop="expected_area_name" label="预期区域" width="105" show-overflow-tooltip>
                <template #default="{ row }">{{ row.expected_area_name || '-' }}</template>
              </el-table-column>
              <el-table-column label="处理状态" width="95">
                <template #default="{ row }">
                  <el-tag v-if="row.handle_status === 'pending'" size="small" type="warning">待处理</el-tag>
                  <span v-else class="muted">{{ DIFF_HANDLE[row.handle_status] }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="handle_remark" label="处理说明" min-width="100" show-overflow-tooltip />
              <el-table-column prop="handler_name" label="处理人" width="90">
                <template #default="{ row }">{{ row.handler_name || '-' }}</template>
              </el-table-column>
              <el-table-column label="操作" width="228" fixed="right">
                <template #default="{ row }">
                  <div v-if="row.handle_status === 'pending' && row.diff_type !== 'surplus'" class="row-actions">
                    <el-button size="small" type="primary" plain @click="handleDiff(row, 'recovered')">找回</el-button>
                    <el-tooltip content="仅「未找到」差异可转报废" :disabled="row.diff_type === 'missing'" placement="top">
                      <span><el-button size="small" type="danger" plain :disabled="row.diff_type !== 'missing'" @click="handleDiff(row, 'scrap_apply')">转报废</el-button></span>
                    </el-tooltip>
                    <el-button size="small" @click="handleDiff(row, 'closed')">关闭</el-button>
                  </div>
                  <span v-else-if="row.diff_type === 'surplus'" class="muted">盘盈已登记</span>
                  <span v-else class="muted">已处理</span>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </template>
    </el-drawer>

    <QrScanner v-model="scannerVisible" @decoded="onCameraScan" />

    <el-dialog v-model="abnormalDialog" title="标记位置异常" class="dlg-md">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ abnormalRow?.asset_name }}（{{ abnormalRow?.asset_no }}）</el-form-item>
        <el-form-item label="实际区域">
          <el-select v-model="abnormalArea" style="width: 100%" placeholder="选择实际所在区域（可同步更正台账）">
            <el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="abnormalRemark" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="abnormalDialog = false">取消</el-button>
        <el-button type="primary" @click="doAbnormal">保存标记</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref, reactive, computed, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import { INV_RESULT, INV_RESULT_TAG, DIFF_TYPE, DIFF_TYPE_TAG, DIFF_HANDLE, INV_TASK_STATUS, INV_TASK_STATUS_TAG } from '../../utils/status'
import QrScanner from '../../components/QrScanner.vue'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const scannerVisible = ref(false)

/** 摄像头扫码结果复用扫码枪逻辑 */
function onCameraScan(no) {
  scanNo.value = no
  scanCheck()
}

const list = ref([])
const total = ref(0)
const loading = ref(false)
const areas = ref([])
const catTree = ref([])
const createDialog = ref(false)
const form = reactive({ name: '', scope: 'all', category_id: null, area_id: null, user_id: null, remark: '' })
const detailVisible = ref(false)
const current = ref(null)
const items = ref([])
const allItems = ref([])
const itemFilter = ref('')
const detailTab = ref('items')
const diffs = ref([])
const pendingDiffCount = computed(() => diffs.value.filter((d) => d.handle_status === 'pending').length)
const scanNo = ref('')
const scanInput = ref()
const abnormalDialog = ref(false)
const abnormalRow = ref(null)
const abnormalArea = ref(null)
const abnormalRemark = ref('')
const query = reactive({ status: '', keyword: '', page: 1, page_size: 30 })

const scopeText = (row) => ({ all: '全部资产', category: '按分类', area: '按区域', user: `按使用人：${row.target_user_name || '-'}` }[row.scope])
const userOptions = ref([])

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/inventory/tasks', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
function openCreate() {
  Object.assign(form, { name: '', scope: 'all', category_id: null, area_id: null, user_id: null, remark: '' })
  http.get('/sys/users/options').then((d) => (userOptions.value = d))
  createDialog.value = true
}
async function create() {
  if (!form.name) return ElMessage.warning('请填写任务名称')
  await http.post('/inventory/tasks', form)
  ElMessage.success('任务已创建')
  createDialog.value = false
  load(1)
}

async function openDetail(row) {
  current.value = row
  itemFilter.value = ''
  detailTab.value = row.status === 'in_progress' ? 'items' : 'diffs'
  detailVisible.value = true
  await refreshItems()
  loadDiffs()
  nextTick(() => scanInput.value?.focus())
}
async function loadDiffs() {
  diffs.value = await http.get(`/inventory/tasks/${current.value.id}/diffs`)
}
async function refreshItems() {
  const data = await http.get(`/inventory/tasks/${current.value.id}`, { params: { result: itemFilter.value || undefined } })
  current.value = { ...current.value, ...data.task }
  allItems.value = data.items
  items.value = data.items
}
function filterItems() { refreshItems() }
async function scanCheck() {
  if (!scanNo.value) return
  const no = scanNo.value
  try {
    await http.post(`/inventory/tasks/${current.value.id}/check`, { asset_no: no, result: 'normal' })
    ElMessage.success(`${no} 核对正常`)
  } catch {
    // 范围外/不存在：提供盘盈登记入口
    try {
      await ElMessageBox.confirm(`资产「${no}」不在本次盘点范围内，是否登记为盘盈？`, '盘盈登记', { type: 'warning', confirmButtonText: '登记盘盈', cancelButtonText: '取消' })
      await http.post(`/inventory/tasks/${current.value.id}/surplus`, { asset_no: no, remark: '扫码发现范围外资产' })
      ElMessage.success('盘盈已登记')
      loadDiffs()
    } catch { /* 用户取消 */ }
  }
  scanNo.value = ''
  scanInput.value?.focus()
  refreshItems()
  load()
}
async function handleDiff(row, status) {
  if (status === 'recovered') {
    await ElMessageBox.confirm(`确认资产「${row.asset_name}」已找回？明细将恢复为正常。`, '差异处理', { type: 'info' })
  } else if (status === 'scrap_apply') {
    await ElMessageBox.confirm(`确认将「${row.asset_name}」转报废申请？将生成报废单等待审批。`, '差异处理', { type: 'warning' })
  }
  const { value } = status === 'closed'
    ? await ElMessageBox.prompt('填写关闭说明（如已核实丢失原因）', '确认关闭', { type: 'warning' })
    : { value: '' }
  await http.put(`/inventory/diffs/${row.id}/handle`, { handle_status: status, handle_remark: value || '' })
  ElMessage.success('差异已处理')
  loadDiffs()
  refreshItems()
  load()
}
async function mark(row, result) {
  if (result === 'missing') {
    await ElMessageBox.confirm(`确认将「${row.asset_name}」标记为未找到？`, '提示', { type: 'warning' })
  }
  await http.post(`/inventory/tasks/${current.value.id}/check`, { item_id: row.id, result })
  refreshItems()
  load()
}
async function uploadPhoto(row, file) {
  const fd = new FormData()
  fd.append('file', file.raw)
  try {
    await http.post(`/inventory/items/${row.id}/photo`, fd, { headers: { 'Content-Type': 'multipart/form-data' } })
    ElMessage.success('照片已留存')
    refreshItems()
  } catch { /* 拦截器已提示 */ }
}
function openAbnormal(row) {
  abnormalRow.value = row
  abnormalArea.value = null
  abnormalRemark.value = ''
  abnormalDialog.value = true
}
async function doAbnormal() {
  if (!abnormalArea.value && !abnormalRemark.value) return ElMessage.warning('请选择实际区域或填写备注')
  await http.post(`/inventory/tasks/${current.value.id}/check`,
    { item_id: abnormalRow.value.id, result: 'abnormal', actual_area_id: abnormalArea.value, remark: abnormalRemark.value })
  ElMessage.success('已标记位置异常')
  abnormalDialog.value = false
  refreshItems()
  load()
}
async function complete() {
  const pending = current.value.pending_count || 0
  if (pending) {
    await ElMessageBox.confirm(`仍有 ${pending} 项未盘点，确认完成？完成后未盘项保持"未盘"状态。`, '完成确认', { type: 'warning' })
  } else {
    await ElMessageBox.confirm('确认完成本次盘点？', '提示', { type: 'info' })
  }
  await http.post(`/inventory/tasks/${current.value.id}/complete`)
  ElMessage.success('盘点已完成，未处理差异已生成差异单')
  current.value = { ...current.value, status: 'completed' }
  detailTab.value = 'diffs'
  loadDiffs()
  load()
}
async function exportResult() {
  const blob = await http.get(`/inventory/tasks/${current.value.id}/export`, { responseType: 'blob' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `盘点结果-${current.value.task_no}.xlsx`
  a.click()
  URL.revokeObjectURL(url)
}
async function cancel(row) {
  await ElMessageBox.confirm(`确认取消任务「${row.name}」？取消后任务不可继续盘点，已盘数据保留，无法恢复为进行中。`, '取消确认', { type: 'warning', confirmButtonText: '确认取消' })
  await http.post(`/inventory/tasks/${row.id}/cancel`)
  load()
}
async function del(row) {
  await ElMessageBox.confirm(`确认删除任务「${row.name}」及其全部盘点明细与差异记录？删除后无法恢复。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/inventory/tasks/${row.id}`)
  load()
}
onMounted(async () => {
  load()
  const [ar, ct] = await Promise.all([http.get('/sys/areas'), http.get('/sys/categories')])
  areas.value = ar
  catTree.value = ct
})
</script>

<style scoped>
.scan-bar { background: #f0f9eb; border: 1px solid #e1f3d8; border-radius: 8px; padding: 12px; margin-bottom: 12px; }
</style>
