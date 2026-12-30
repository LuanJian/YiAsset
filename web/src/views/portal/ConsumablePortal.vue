<template>
  <div>
    <div class="page-card">
      <div class="toolbar">
        <el-input v-model="keyword" placeholder="搜索耗材名称" style="width: 220px" clearable @keyup.enter="load" @clear="load">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <span class="muted">办公用品自助领取，领取后自动登记记录，库存不足将无法领取</span>
      </div>
      <el-row :gutter="14">
        <el-col v-for="c in list" :key="c.id" :xs="12" :sm="8" :md="6" style="margin-bottom: 14px">
          <div class="cons-card" :class="{ soldout: c.sold_out }">
            <div class="cons-name">{{ c.name }}</div>
            <div class="muted">{{ c.ctype }}</div>
            <div class="cons-stock">
              库存 <b :style="{ color: c.sold_out ? '#f56c6c' : '#67c23a' }">{{ c.stock }}</b> {{ c.unit }}
              <span v-if="c.price" class="muted">· ￥{{ c.price }}/{{ c.unit }}</span>
            </div>
            <el-button size="small" type="primary" :disabled="c.sold_out" @click="openTake(c)">领用</el-button>
          </div>
        </el-col>
      </el-row>
      <el-empty v-if="!loading && !list.length" description="暂无可领用的耗材，可联系资产管理员入库" />
    </div>

    <div class="page-card" style="margin-top: 16px">
      <h3 style="margin: 0 0 10px">我的领用记录</h3>
      <el-table :data="myRecords" size="small">
        <el-table-column prop="created_at" label="时间" width="165" />
        <el-table-column prop="consumable_name" label="耗材" min-width="140" />
        <el-table-column label="数量" width="90">
          <template #default="{ row }">{{ row.quantity }} {{ row.unit }}</template>
        </el-table-column>
        <el-table-column prop="remark" label="用途" min-width="150" show-overflow-tooltip />
      </el-table>
      <TablePager v-model="recQuery.page" v-model:size="recQuery.page_size" :total="total" @change="loadRecords" />
    </div>

    <el-dialog v-model="dialog" :title="`领用 - ${taking?.name}`" class="dlg-sm">
      <el-form label-width="90px">
        <el-form-item label="当前库存">{{ taking?.stock }} {{ taking?.unit }}</el-form-item>
        <el-form-item label="领用数量">
          <el-input-number v-model="qty" :min="1" :max="taking?.stock || 1" style="width: 100%" />
        </el-form-item>
        <el-form-item label="用途说明">
          <el-input v-model="reason" type="textarea" :rows="2" placeholder="如：部门日常办公使用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="submit">确认领用</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref, reactive } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../../api'
import TablePager from '../../components/TablePager.vue'

const list = ref([])
const loading = ref(false)
const keyword = ref('')
const dialog = ref(false)
const taking = ref(null)
const qty = ref(1)
const reason = ref('')
const myRecords = ref([])
const total = ref(0)
const recQuery = reactive({ page: 1, page_size: 30 })

async function load() {
  loading.value = true
  try { list.value = await http.get('/portal/consumables', { params: { keyword: keyword.value || undefined } }) } finally { loading.value = false }
}
async function loadRecords() {
  const data = await http.get('/portal/my-consumables', { params: recQuery })
  myRecords.value = data.list
  total.value = data.total
}
function openTake(c) {
  taking.value = c
  qty.value = 1
  reason.value = ''
  dialog.value = true
}
async function submit() {
  await http.post('/portal/consumable-applies', { consumable_id: taking.value.id, quantity: qty.value, reason: reason.value })
  ElMessage.success('领用成功，已自动登记')
  dialog.value = false
  load()
  loadRecords()
}
onMounted(() => { load(); loadRecords() })
</script>

<style scoped>
.cons-card { background: #fff; border: 1px solid #ebeef5; border-radius: 8px; padding: 14px; display: flex; flex-direction: column; gap: 6px; }
.cons-card:hover { box-shadow: 0 2px 12px rgba(0, 21, 41, 0.08); }
.cons-card.soldout { opacity: 0.55; }
.cons-name { font-weight: 600; font-size: var(--ams-fs-md); }
.cons-stock { font-size: var(--ams-fs-sub); }
</style>
