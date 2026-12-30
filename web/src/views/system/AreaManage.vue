<template>
  <div class="page-card">
    <div class="toolbar">
      <el-button type="primary" @click="openAdd()"><el-icon><Plus /></el-icon>新增区域</el-button>
    </div>
    <el-table :data="list" v-loading="loading">
      <el-table-column prop="name" label="区域名称" min-width="150" />
      <el-table-column prop="code" label="编码" width="80" />
      <el-table-column prop="type" label="类型" width="80" />
      <el-table-column prop="location" label="位置说明" min-width="150" />
      <el-table-column prop="remark" label="备注" width="140" show-overflow-tooltip  v-if="!bp.mobile"/>
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <StatusTag :value="!!row.status" :text-map="ENABLE_STATUS" :tag-map="ENABLE_STATUS_TAG" />
        </template>
      </el-table-column>
      <el-table-column prop="asset_count" label="资产数" width="85" />
      <el-table-column label="操作" width="130" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" plain @click="del(row)">删除</el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="form.id ? '编辑区域' : '新增区域'" class="dlg-md">
      <el-form :model="form" label-width="90px">
        <el-form-item label="区域名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="区域编码"><el-input v-model="form.code" placeholder="如 A-3F" /></el-form-item>
        <el-form-item label="类型">
          <el-select v-model="form.type" style="width: 100%">
            <el-option v-for="t in ['办公区', '机房', '仓库', '其他']" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="位置说明"><el-input v-model="form.location" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" :rows="2" /></el-form-item>
        <el-form-item label="状态"><el-switch v-model="form.statusBool" active-text="启用" inactive-text="停用" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import StatusTag from '../../components/StatusTag.vue'
import { ENABLE_STATUS, ENABLE_STATUS_TAG } from '../../utils/status'

const list = ref([])
const loading = ref(false)
const dialog = ref(false)
const form = reactive({ id: null, name: '', code: '', type: '办公区', location: '', remark: '', statusBool: true })

async function load() {
  loading.value = true
  try { list.value = await http.get('/sys/areas') } finally { loading.value = false }
}
function openAdd() {
  Object.assign(form, { id: null, name: '', code: '', type: '办公区', location: '', remark: '', statusBool: true })
  dialog.value = true
}
function openEdit(row) {
  Object.assign(form, { id: row.id, name: row.name, code: row.code, type: row.type, location: row.location, remark: row.remark, statusBool: !!row.status })
  dialog.value = true
}
async function save() {
  if (!form.name) return ElMessage.warning('请填写区域名称')
  const body = { name: form.name, code: form.code, type: form.type, location: form.location, remark: form.remark, status: form.statusBool ? 1 : 0 }
  if (form.id) await http.put(`/sys/areas/${form.id}`, body)
  else await http.post('/sys/areas', body)
  ElMessage.success('保存成功')
  dialog.value = false
  load()
}
async function del(row) {
  await ElMessageBox.confirm(`确认删除区域「${row.name}」？删除后无法恢复；区域内仍有资产时会被后端拦截。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/sys/areas/${row.id}`)
  ElMessage.success('已删除')
  load()
}
onMounted(load)
</script>
