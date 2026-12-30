<template>
  <div :class="{ 'page-card': !embedded }">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="标题关键字" style="width: 200px" clearable @keyup.enter="load(1)" />
      <el-select v-model="query.status" placeholder="状态" style="width: 110px" clearable>
        <el-option label="已发布" value="published" /><el-option label="草稿" value="draft" />
      </el-select>
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <div class="spacer" />
      <el-button type="primary" @click="openAdd"><el-icon><Plus /></el-icon>发布公告</el-button>
    </div>
    <el-card shadow="never" class="settings-table">
      <el-table :data="list" v-loading="loading">
        <el-table-column prop="title" label="标题" min-width="240" show-overflow-tooltip />
        <el-table-column label="置顶" width="70">
          <template #default="{ row }">
            <el-switch :model-value="!!row.is_top" @change="toggleTop(row)" />
          </template>
        </el-table-column>
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <StatusTag :value="row.status" :text-map="NOTICE_STATUS" :tag-map="NOTICE_STATUS_TAG" />
          </template>
        </el-table-column>
        <el-table-column prop="publisher_name" label="发布人" width="100" show-overflow-tooltip v-if="!bp.mobile" />
        <el-table-column prop="created_at" label="发布时间" width="165" v-if="!bp.mobile" />
        <el-table-column label="操作" width="186" fixed="right">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button size="small" @click="openEdit(row)">编辑</el-button>
              <el-button size="small" @click="toggleStatus(row)">{{ row.status === 'published' ? '转草稿' : '发布' }}</el-button>
              <el-button size="small" type="danger" plain @click="del(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>
      <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />
    </el-card>

    <el-dialog v-model="dialog" :title="form.id ? '编辑公告' : '发布公告'" class="dlg-lg">
      <el-form :model="form" label-width="80px">
        <el-form-item label="标题"><el-input v-model="form.title" /></el-form-item>
        <el-form-item label="内容"><el-input v-model="form.content" type="textarea" :rows="8" /></el-form-item>
        <el-form-item label="置顶"><el-switch v-model="form.isTop" /></el-form-item>
        <el-form-item label="立即发布"><el-switch v-model="form.publishNow" :disabled="!!form.id" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
defineProps({ embedded: { type: Boolean, default: false } })
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import TablePager from '../../components/TablePager.vue'
import StatusTag from '../../components/StatusTag.vue'
import { NOTICE_STATUS, NOTICE_STATUS_TAG } from '../../utils/status'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const dialog = ref(false)
const query = reactive({ keyword: '', status: null, page: 1, page_size: 30 })
const form = reactive({ id: null, title: '', content: '', isTop: true, publishNow: true })

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/sys/notices', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
function openAdd() {
  Object.assign(form, { id: null, title: '', content: '', isTop: false, publishNow: true })
  dialog.value = true
}
function openEdit(row) {
  Object.assign(form, { id: row.id, title: row.title, content: row.content, isTop: !!row.is_top, publishNow: row.status === 'published' })
  dialog.value = true
}
async function save() {
  if (!form.title || !form.content) return ElMessage.warning('标题与内容必填')
  const body = { title: form.title, content: form.content, is_top: form.isTop, status: form.publishNow ? 'published' : 'draft' }
  if (form.id) await http.put(`/sys/notices/${form.id}`, body)
  else await http.post('/sys/notices', body)
  ElMessage.success('保存成功')
  dialog.value = false
  load()
}
async function toggleTop(row) {
  await http.put(`/sys/notices/${row.id}`, { is_top: row.is_top ? 0 : 1 })
  load()
}
async function toggleStatus(row) {
  await http.put(`/sys/notices/${row.id}`, { status: row.status === 'published' ? 'draft' : 'published' })
  ElMessage.success('已更新')
  load()
}
async function del(row) {
  await ElMessageBox.confirm(`确认删除公告「${row.title}」？删除后员工端将不再显示，无法恢复。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/sys/notices/${row.id}`)
  ElMessage.success('已删除')
  load()
}
onMounted(load)
</script>
