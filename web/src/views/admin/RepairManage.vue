<template>
  <div class="page-card">
    <div class="toolbar">
      <el-radio-group v-model="query.status" @change="load(1)">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button v-for="(t, k) in REPAIR_STATUS" :key="k" :value="k">{{ t }}</el-radio-button>
      </el-radio-group>
      <el-input v-model="query.keyword" placeholder="工单号/资产/报修人" style="width: 200px" clearable @keyup.enter="load(1)" />
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <template #empty>
        <el-empty :description="query.status || query.keyword ? '没有符合条件的记录，试试清空筛选条件' : '还没有维修工单，员工在门户提交报修后会显示在这里'" :image-size="80" />
      </template>
      <el-table-column prop="order_no" label="工单号" width="130" />
      <el-table-column label="资产" min-width="100" show-overflow-tooltip>
        <template #default="{ row }">{{ row.asset_name }}<span class="muted">（{{ row.asset_no }}）</span></template>
      </el-table-column>
      <el-table-column prop="reporter_name" label="报修人" width="80"  show-overflow-tooltip/>
      <el-table-column prop="fault_desc" label="故障描述" min-width="90" show-overflow-tooltip />
      <el-table-column label="状态" width="78">
        <template #default="{ row }"><StatusTag :value="row.status" :text-map="REPAIR_STATUS" :tag-map="REPAIR_STATUS_TAG" /></template>
      </el-table-column>
      <el-table-column prop="handler_name" label="处理人" width="80" show-overflow-tooltip>
        <template #default="{ row }">{{ row.handler_name || '-' }}</template>
      </el-table-column>
      <el-table-column prop="cost" label="维修费用" width="79">
        <template #default="{ row }">{{ row.cost ? '￥' + row.cost : '-' }}</template>
      </el-table-column>
      <el-table-column label="IT 工单" width="136">
        <template #default="{ row }">
          <a v-if="row.yidesk_ticket_url" :href="row.yidesk_ticket_url" target="_blank" class="ticket-link">
            {{ row.yidesk_ticket_no || ('工单#' + row.yidesk_ticket_id) }}
          </a>
          <div v-else-if="row.sync_status === 'failed'" class="row-actions" style="justify-content: flex-start">
            <el-tag size="small" type="danger">同步失败</el-tag>
            <el-button size="small" type="primary" plain @click="retrySync(row)">重试</el-button>
          </div>
          <span v-else-if="row.sync_status === 'synced'" class="muted">已同步</span>
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="报修时间" width="165"  v-if="!bp.mobile"/>
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip :disabled="row.status === 'pending'" content="仅「待受理」工单可受理" placement="top">
              <span><el-button size="small" type="primary" plain :disabled="row.status !== 'pending'" @click="accept(row)">受理</el-button></span>
            </el-tooltip>
            <el-tooltip :disabled="row.status === 'repairing'" content="仅「维修中」工单可登记完成" placement="top">
              <span><el-button size="small" :disabled="row.status !== 'repairing'" @click="openFinish(row)">维修完成</el-button></span>
            </el-tooltip>
            <el-tooltip :disabled="row.status === 'repairing'" content="仅「维修中」工单可转报废" placement="top">
              <span><el-button size="small" type="danger" plain :disabled="row.status !== 'repairing'" @click="openScrap(row)">转报废</el-button></span>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="finishDialog" title="维修完成登记" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="维修费用"><el-input-number v-model="finish.cost" :min="0" :precision="2" style="width: 100%" /></el-form-item>
        <el-form-item label="处理说明"><el-input v-model="finish.handle_remark" type="textarea" :rows="3" placeholder="更换配件、处理方式等" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="finishDialog = false">取消</el-button>
        <el-button type="primary" @click="doFinish">确认完成</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="scrapDialog" title="维修转报废" class="dlg-lg">
      <el-alert type="warning" :closable="false" style="margin-bottom: 12px"
        title="确认后资产将转为报废状态并清空使用人，不可恢复，请谨慎操作！" />
      <el-form label-width="90px">
        <el-form-item label="报废原因"><el-input v-model="scrapReason" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="scrapDialog = false">取消</el-button>
        <el-button type="danger" @click="doScrap">确认转报废</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import { REPAIR_STATUS, REPAIR_STATUS_TAG } from '../../utils/status'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const finishDialog = ref(false)
const finishRow = ref(null)
const finish = reactive({ cost: 0, handle_remark: '' })
const scrapDialog = ref(false)
const scrapRow = ref(null)
const scrapReason = ref('')
const query = reactive({ status: '', keyword: '', page: 1, page_size: 30 })

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/repairs', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
async function accept(row) {
  await ElMessageBox.confirm(`受理工单 ${row.order_no}？受理后资产将转为"维修中"。`, '受理确认', { type: 'info' })
  await http.put(`/repairs/${row.id}/accept`)
  ElMessage.success('已受理')
  load()
}
function openFinish(row) {
  finishRow.value = row
  Object.assign(finish, { cost: 0, handle_remark: '' })
  finishDialog.value = true
}
async function doFinish() {
  await http.put(`/repairs/${finishRow.value.id}/finish`, finish)
  ElMessage.success('工单已完成，资产恢复在用')
  finishDialog.value = false
  load()
}
function openScrap(row) {
  scrapRow.value = row
  scrapReason.value = ''
  scrapDialog.value = true
}
async function doScrap() {
  if (!scrapReason.value) return ElMessage.warning('请填写报废原因')
  await http.put(`/repairs/${scrapRow.value.id}/scrap`, { reason: scrapReason.value })
  ElMessage.success('已转报废')
  scrapDialog.value = false
  load()
}
onMounted(load)

async function retrySync(row) {
  await http.put(`/repairs/${row.id}/retry-sync`)
  ElMessage.success('已加入重试队列（60 秒内自动重试）')
  load()
}
</script>

<style scoped>
.ticket-link { color: #409eff; font-size: var(--ams-fs-sm); }
</style>
