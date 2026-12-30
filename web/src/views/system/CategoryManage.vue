<template>
  <div class="page-card">
    <div class="toolbar">
      <el-button type="primary" @click="openAdd(null)"><el-icon><Plus /></el-icon>新增根分类</el-button>
      <span class="muted">支持两级分类，如：电子设备 → 笔记本电脑</span>
    </div>
    <el-table :data="tree" row-key="id" default-expand-all v-loading="loading">
      <el-table-column prop="name" label="分类名称" min-width="180" />
      <el-table-column prop="code" label="编码" width="80" />
      <el-table-column label="编号前缀" width="85">
        <template #default="{ row }">
          <el-tag v-if="row.no_prefix" size="small">{{ row.no_prefix }}</el-tag>
          <span v-else class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <StatusTag :value="!!row.status" :text-map="ENABLE_STATUS" :tag-map="ENABLE_STATUS_TAG" />
        </template>
      </el-table-column>
      <el-table-column prop="asset_count" label="资产数" width="85" />
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <div class="row-actions">
            <el-tooltip content="仅根分类可新增子分类" :disabled="!row.parent_id" placement="top">
              <span><el-button size="small" type="primary" plain :disabled="!!row.parent_id" @click="openAdd(row.id)">新增子类</el-button></span>
            </el-tooltip>
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" plain @click="del(row)">删除</el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="form.id ? '编辑分类' : '新增分类'" class="dlg-md">
      <el-form :model="form" label-width="90px">
        <el-form-item label="上级分类">
          <el-tree-select v-model="form.parent_id" :data="parentOptions" check-strictly clearable placeholder="不选则为根分类" style="width: 100%" />
        </el-form-item>
        <el-form-item label="分类名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="分类编码"><el-input v-model="form.code" placeholder="如 BJB" /></el-form-item>
        <el-form-item v-if="!form.parent_id" label="编号前缀">
          <el-input v-model="form.no_prefix" placeholder="2-6 位大写字母，如 PC / MON / PRN" style="width: 200px" />
          <div class="muted">决定该类资产的编号前缀（打通 YiDesk 用），子分类自动继承根分类前缀</div>
        </el-form-item>
        <el-form-item label="排序"><el-input-number v-model="form.sort" :min="0" /></el-form-item>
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
import { onMounted, ref, computed, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import StatusTag from '../../components/StatusTag.vue'
import { ENABLE_STATUS, ENABLE_STATUS_TAG } from '../../utils/status'

const tree = ref([])
const loading = ref(false)
const dialog = ref(false)
const form = reactive({ id: null, parent_id: null, name: '', code: '', no_prefix: '', sort: 0, statusBool: true })

async function load() {
  loading.value = true
  try { tree.value = await http.get('/sys/categories') } finally { loading.value = false }
}

const parentOptions = computed(() => {
  const options = []
  const walk = (nodes) => {
    for (const n of nodes) {
      if (n.id !== form.id) {
        options.push({ value: n.id, label: n.name })
        walk(n.children || [])
      }
    }
  }
  walk(tree.value)
  return options
})

function openAdd(parentId) {
  Object.assign(form, { id: null, parent_id: parentId, name: '', code: '', no_prefix: '', sort: 0, statusBool: true })
  dialog.value = true
}
function openEdit(row) {
  Object.assign(form, { id: row.id, parent_id: row.parent_id, name: row.name, code: row.code, no_prefix: row.no_prefix || '', sort: row.sort, statusBool: !!row.status })
  dialog.value = true
}
async function save() {
  if (!form.name) return ElMessage.warning('请填写分类名称')
  const body = { name: form.name, code: form.code, no_prefix: form.no_prefix || null, parent_id: form.parent_id, sort: form.sort, status: form.statusBool ? 1 : 0 }
  if (form.id) await http.put(`/sys/categories/${form.id}`, body)
  else await http.post('/sys/categories', body)
  ElMessage.success('保存成功')
  dialog.value = false
  load()
}
async function del(row) {
  await ElMessageBox.confirm(`确认删除分类「${row.name}」？删除后无法恢复；该分类下仍有资产或存在下级分类时会被后端拦截。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/sys/categories/${row.id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>
