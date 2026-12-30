<template>
  <div class="page-card">
    <div class="toolbar">
      <el-radio-group v-model="query.status" @change="load(1)">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button v-for="(t, k) in RETURN_STATUS" :key="k" :value="k">{{ t }}</el-radio-button>
      </el-radio-group>
      <el-input v-model="query.keyword" placeholder="单号/资产/申请人" style="width: 200px" clearable @keyup.enter="load(1)" />
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <template #empty>
        <el-empty :description="query.status || query.keyword ? '没有符合条件的记录，试试清空筛选条件' : '还没有归还申请，员工在门户发起归还后会显示在这里'" :image-size="80" />
      </template>
      <el-table-column prop="return_no" label="归还单号" width="128" />
      <el-table-column label="资产" min-width="110" show-overflow-tooltip>
        <template #default="{ row }">{{ row.asset_name }}<span class="muted">（{{ row.asset_no }}）</span></template>
      </el-table-column>
      <el-table-column prop="applicant_name" label="申请人" width="84"  show-overflow-tooltip/>
      <el-table-column prop="reason" label="归还原因" min-width="110" show-overflow-tooltip />
      <el-table-column label="状态" width="84">
        <template #default="{ row }"><StatusTag :value="row.status" :text-map="RETURN_STATUS" :tag-map="RETURN_STATUS_TAG" /></template>
      </el-table-column>
      <el-table-column prop="accept_remark" label="验收意见" width="90" show-overflow-tooltip />
      <el-table-column prop="acceptor_name" label="验收人" width="84" show-overflow-tooltip>
        <template #default="{ row }">{{ row.acceptor_name || '-' }}</template>
      </el-table-column>
      <el-table-column prop="created_at" label="申请时间" width="165"  v-if="!bp.mobile"/>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip content="仅「待验收」单据可验收" :disabled="row.status === 'pending'" placement="top">
              <span><el-button size="small" type="primary" plain :disabled="row.status !== 'pending'" @click="openAccept(row)">验收通过</el-button></span>
            </el-tooltip>
            <el-tooltip content="仅「待验收」单据可拒绝" :disabled="row.status === 'pending'" placement="top">
              <span><el-button size="small" type="danger" plain :disabled="row.status !== 'pending'" @click="actReject(row)">拒绝</el-button></span>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="acceptDialog" title="归还验收" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ accepting?.asset_name }}（{{ accepting?.asset_no }}）</el-form-item>
        <el-form-item label="回库区域">
          <el-select v-model="acceptArea" style="width: 100%" clearable placeholder="默认为资产当前区域">
            <el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="验收意见"><el-input v-model="acceptRemark" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="acceptDialog = false">取消</el-button>
        <el-button type="success" @click="doAccept">确认验收入库</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import { RETURN_STATUS, RETURN_STATUS_TAG } from '../../utils/status'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const areas = ref([])
const acceptDialog = ref(false)
const accepting = ref(null)
const acceptArea = ref(null)
const acceptRemark = ref('')
const query = reactive({ status: '', keyword: '', page: 1, page_size: 30 })

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/returns', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
function openAccept(row) {
  accepting.value = row
  acceptArea.value = null
  acceptRemark.value = ''
  acceptDialog.value = true
}
async function doAccept() {
  await http.put(`/returns/${accepting.value.id}/accept`, { area_id: acceptArea.value, accept_remark: acceptRemark.value || '验收通过' })
  ElMessage.success('验收通过，资产已回库')
  acceptDialog.value = false
  load()
}
async function actReject(row) {
  const { value } = await ElMessageBox.prompt('请填写拒绝原因（将通知申请人）', '验收拒绝', { inputPlaceholder: '如：设备外观损坏严重', type: 'warning' })
  await http.put(`/returns/${row.id}/reject`, { accept_remark: value || '验收不通过' })
  ElMessage.success('已拒绝，资产恢复在用')
  load()
}
onMounted(async () => { load(); areas.value = await http.get('/sys/areas') })
</script>
