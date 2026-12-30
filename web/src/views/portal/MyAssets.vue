<template>
  <div class="page-card">
    <div class="toolbar"><h3 style="margin: 0">我的资产（{{ list.length }}）</h3></div>
    <el-alert v-if="pendingCount" type="warning" :closable="false" style="margin-bottom: 14px"
      :title="`您有 ${pendingCount} 件调拨资产待签收，请核对实物后点击卡片上的「签收」`" show-icon />
    <el-row :gutter="14">
      <el-col v-for="a in list" :key="a.id" :xs="24" :sm="12" :md="8" style="margin-bottom: 14px">
        <div class="asset-card" :class="{ 'need-confirm': a.pending_confirm }">
          <div class="asset-head">
            <span class="asset-name">{{ a.name }}</span>
            <el-tag v-if="a.pending_confirm" size="small" type="warning">待签收</el-tag>
            <StatusTag v-else size="small" :value="a.status" :text-map="ASSET_STATUS" :tag-map="ASSET_STATUS_TAG" />
          </div>
          <div class="muted">{{ a.asset_no }} · {{ a.category_name }}</div>
          <div class="asset-info">品牌：{{ a.brand || '-' }} / {{ a.model_spec || '-' }}</div>
          <div class="asset-info">存放：{{ a.area_name || '-' }}</div>
          <div class="asset-ops">
            <el-button v-if="a.pending_confirm" size="small" type="success" @click="confirmReceive(a)">签收</el-button>
            <template v-else>
              <el-button size="small" :disabled="a.status !== 'in_use'" @click="openTransfer(a)">转移</el-button>
              <el-button size="small" type="warning" plain :disabled="a.status !== 'in_use'" @click="openRepair(a)">报修</el-button>
              <el-button size="small" type="danger" plain :disabled="a.status !== 'in_use'" @click="openReturn(a)">归还</el-button>
            </template>
          </div>
        </div>
      </el-col>
    </el-row>
    <el-empty v-if="!list.length" description="您名下暂无资产，可前往「资产查询」申请领用" />

    <el-dialog v-model="transferDialog" title="资产转移申请" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ transferAsset?.name }}（{{ transferAsset?.asset_no }}）</el-form-item>
        <el-form-item label="转移给同事">
          <el-select v-model="tf.to_user_id" filterable clearable style="width: 100%" placeholder="可选">
            <el-option v-for="u in users" :key="u.id" :label="`${u.real_name}（${u.dept_name || ''}）`" :value="u.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="调整位置">
          <el-select v-model="tf.to_area_id" clearable style="width: 100%" placeholder="可选">
            <el-option v-for="a in areas" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="转移原因"><el-input v-model="tf.reason" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="transferDialog = false">取消</el-button>
        <el-button type="primary" @click="submitTransfer">提交申请</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="repairDialog" title="资产报修" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ repairAsset?.name }}（{{ repairAsset?.asset_no }}）</el-form-item>
        <el-form-item label="故障描述">
          <el-input v-model="fault_desc" type="textarea" :rows="3" placeholder="描述设备故障现象，便于维修判断" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="repairDialog = false">取消</el-button>
        <el-button type="primary" @click="submitRepair">提交报修</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="returnDialog" title="资产归还申请" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ returnAsset?.name }}（{{ returnAsset?.asset_no }}）</el-form-item>
        <el-form-item label="归还原因">
          <el-input v-model="returnReason" type="textarea" :rows="3" placeholder="如：项目结束、离职交接等" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="returnDialog = false">取消</el-button>
        <el-button type="primary" @click="submitReturn">提交申请</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref, reactive, computed } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../../api'
import { ASSET_STATUS_TAG, ASSET_STATUS } from '../../utils/status'
import StatusTag from '../../components/StatusTag.vue'

const list = ref([])
const users = ref([])
const areas = ref([])
const pendingCount = computed(() => list.value.filter((a) => a.pending_confirm).length)

async function confirmReceive(a) {
  await http.put(`/portal/transfer-confirms/${a.pending_confirm.transfer_id}`)
  ElMessage.success('签收成功，资产已正式交由您使用')
  load()
}
const transferDialog = ref(false)
const transferAsset = ref(null)
const tf = reactive({ to_user_id: null, to_area_id: null, reason: '' })
const repairDialog = ref(false)
const repairAsset = ref(null)
const fault_desc = ref('')
const returnDialog = ref(false)
const returnAsset = ref(null)
const returnReason = ref('')

async function load() {
  list.value = await http.get('/portal/my-assets')
}
function openTransfer(a) {
  transferAsset.value = a
  Object.assign(tf, { to_user_id: null, to_area_id: null, reason: '' })
  transferDialog.value = true
}
async function submitTransfer() {
  if (!tf.to_user_id && !tf.to_area_id) return ElMessage.warning('请选择接收人或调整位置')
  if (!tf.reason) return ElMessage.warning('请填写转移原因')
  await http.post('/portal/transfer-applies', { asset_id: transferAsset.value.id, ...tf })
  ElMessage.success('转移申请已提交')
  transferDialog.value = false
}
function openRepair(a) {
  repairAsset.value = a
  fault_desc.value = ''
  repairDialog.value = true
}
async function submitRepair() {
  if (!fault_desc.value) return ElMessage.warning('请描述故障现象')
  await http.post('/portal/repair-applies', { asset_id: repairAsset.value.id, fault_desc: fault_desc.value })
  ElMessage.success('报修申请已提交')
  repairDialog.value = false
}
function openReturn(a) {
  returnAsset.value = a
  returnReason.value = ''
  returnDialog.value = true
}
async function submitReturn() {
  await http.post('/portal/return-applies', { asset_id: returnAsset.value.id, reason: returnReason.value || '个人申请归还' })
  ElMessage.success('归还申请已提交，请等待验收')
  returnDialog.value = false
  load()
}
onMounted(async () => {
  load()
  const [us, ar] = await Promise.all([http.get('/sys/users/options'), http.get('/sys/areas')])
  users.value = us
  areas.value = ar
})
</script>

<style scoped>
.asset-card { background: #fff; border: 1px solid #ebeef5; border-radius: 8px; padding: 14px; }
.asset-card.need-confirm { border-color: #e6a23c; background: #fdf6ec; }
.asset-card:hover { box-shadow: 0 2px 12px rgba(0, 21, 41, 0.08); }
.asset-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.asset-name { font-weight: 600; font-size: var(--ams-fs-md); }
.asset-info { font-size: var(--ams-fs-sm); color: #606266; margin-top: 4px; }
.asset-ops { margin-top: 10px; display: flex; gap: 4px; }
</style>
