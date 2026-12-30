<template>
  <div class="page-card">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="资产名称 / 编号 / 品牌" style="width: 220px" clearable @keyup.enter="load(1)" />
      <el-select v-model="query.category_id" placeholder="分类" style="width: 150px" clearable>
        <el-option v-for="c in flatCats" :key="c.id" :label="c.label" :value="c.id" />
      </el-select>
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <el-button type="success" plain @click="scannerVisible = true"><el-icon><FullScreen /></el-icon>扫码查询</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <el-table-column prop="asset_no" label="资产编号" width="110" />
      <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
      <el-table-column prop="category_name" label="分类" width="90" />
      <el-table-column label="品牌 / 型号" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">{{ [row.brand, row.model_spec].filter(Boolean).join(' / ') || '-' }}</template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }"><StatusTag :value="row.status" :text-map="ASSET_STATUS" :tag-map="ASSET_STATUS_TAG" /></template>
      </el-table-column>
      <el-table-column label="使用人" width="90" show-overflow-tooltip>
        <template #default="{ row }">{{ row.owner_name || '-' }}</template>
      </el-table-column>
      <el-table-column prop="area_name" label="存放区域" width="105" show-overflow-tooltip />
      <el-table-column label="操作" width="112" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip :content="borrowTip(row)" :disabled="row.can_borrow" placement="top">
              <span>
                <el-button size="small" type="primary" plain :disabled="!row.can_borrow" @click="openBorrow(row)">
                  {{ row.is_mine ? '本人资产' : '申请领用' }}
                </el-button>
              </span>
            </el-tooltip>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="dialog" title="资产领用申请" class="dlg-lg">
      <el-form label-width="100px">
        <el-form-item label="资产">{{ borrowing?.name }}（{{ borrowing?.asset_no }}）</el-form-item>
        <el-form-item label="申请原因">
          <el-input v-model="form.reason" type="textarea" :rows="3" placeholder="如：新员工入职需要电脑、项目临时需要打印机等" />
        </el-form-item>
        <el-form-item label="预计归还日期">
          <el-date-picker v-model="form.expect_return_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="submit">提交申请</el-button>
      </template>
    </el-dialog>

    <QrScanner v-model="scannerVisible" @decoded="onScan" />
  </div>
</template>

<script setup>
import { onMounted, ref, reactive } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../../api'
import { ASSET_STATUS, ASSET_STATUS_TAG } from '../../utils/status'
import QrScanner from '../../components/QrScanner.vue'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const flatCats = ref([])
const dialog = ref(false)
const borrowing = ref(null)
const scannerVisible = ref(false)
const form = reactive({ reason: '', expect_return_date: '' })
const query = reactive({ keyword: '', category_id: null, page: 1, page_size: 30 })

/** 扫码结果：按资产编号定位并打开申请（或提示状态） */
async function onScan(no) {
  const data = await http.get('/portal/assets', { params: { keyword: no, page: 1, page_size: 10 } })
  const hit = data.list.find((a) => a.asset_no === no) || data.list[0]
  if (!hit) return ElMessage.warning(`未找到编号为「${no}」的资产`)
  query.keyword = no
  load(1)
  if (hit.can_borrow) openBorrow(hit)
  else ElMessage.info(`「${hit.name}」当前状态：${hit.is_mine ? '本人资产' : '不可申请'}`)
}

/** 申请领用按钮 tooltip（规范 §3.2：不可操作时保留按钮并置灰，说明原因） */
function borrowTip(row) {
  if (row.is_mine) return '该资产已在你名下，无需申请'
  if (!row.can_borrow) return '该资产当前不可申请（非在库或已报废）'
  return ''
}

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/portal/assets', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
function openBorrow(row) {
  borrowing.value = row
  Object.assign(form, { reason: '', expect_return_date: '' })
  dialog.value = true
}
async function submit() {
  if (!form.reason) return ElMessage.warning('请填写申请原因')
  await http.post('/portal/borrow-applies', { asset_id: borrowing.value.id, ...form })
  ElMessage.success('申请已提交，请等待资产管理员审批')
  dialog.value = false
  load()
}
onMounted(async () => {
  load()
  const cats = await http.get('/sys/categories')
  flatCats.value = []
  const walk = (nodes, prefix) => { for (const n of nodes) { flatCats.value.push({ id: n.id, label: prefix + n.name }); walk(n.children || [], prefix + n.name + ' / ') } }
  walk(cats, '')
})
</script>
