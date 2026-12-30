<template>
  <div :class="{ 'page-card': !embedded }">
    <div class="toolbar">
      <el-button type="primary" @click="openAdd"><el-icon><Plus /></el-icon>新增角色</el-button>
      <span class="muted">内置角色不可删除；权限变更保存后对角色下所有用户即时生效</span>
    </div>
    <el-card shadow="never" class="settings-table">
      <el-table :data="roles" v-loading="loading">
        <el-table-column prop="name" label="角色名称" width="120" />
        <el-table-column prop="code" label="编码" width="110" />
        <el-table-column prop="description" label="说明" min-width="200" show-overflow-tooltip />
        <el-table-column label="权限点数" width="90">
          <template #default="{ row }">{{ row.permission_ids.length }}</template>
        </el-table-column>
        <el-table-column prop="user_count" label="用户数" width="80" />
        <el-table-column label="内置" width="70">
          <template #default="{ row }">
            <el-tag v-if="row.is_builtin" type="info">是</el-tag><span v-else>否</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button size="small" type="primary" plain @click="openPerms(row)">权限配置</el-button>
              <el-button size="small" @click="openEdit(row)">编辑</el-button>
              <el-tooltip content="内置角色不可删除" :disabled="!row.is_builtin" placement="top">
                <span><el-button size="small" type="danger" plain :disabled="!!row.is_builtin" @click="del(row)">删除</el-button></span>
              </el-tooltip>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="editDialog" :title="form.id ? '编辑角色' : '新增角色'" class="dlg-sm">
      <el-form :model="form" label-width="90px">
        <el-form-item label="角色编码"><el-input v-model="form.code" :disabled="!!form.id" placeholder="如 warehouse_admin" /></el-form-item>
        <el-form-item label="角色名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="form.description" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editDialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="permDialog" :title="`权限配置 - ${current?.name || ''}`" class="dlg-lg">
      <el-checkbox v-model="checkAll" :indeterminate="indeterminate" @change="onCheckAll">全选</el-checkbox>
      <el-divider style="margin: 8px 0" />
      <div v-for="mod in permGroups" :key="mod.module" class="perm-group">
        <div class="perm-module">{{ mod.module }}</div>
        <el-checkbox-group v-model="checked" @change="onGroupChange">
          <el-checkbox v-for="p in mod.items" :key="p.id" :value="p.id">{{ p.name }}（{{ p.code }}）</el-checkbox>
        </el-checkbox-group>
      </div>
      <template #footer>
        <el-button @click="permDialog = false">取消</el-button>
        <el-button type="primary" @click="savePerms">保存权限</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
defineProps({ embedded: { type: Boolean, default: false } })
import { onMounted, ref, reactive, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'

const roles = ref([])
const perms = ref([])
const loading = ref(false)
const editDialog = ref(false)
const permDialog = ref(false)
const current = ref(null)
const checked = ref([])
const checkAll = ref(false)
const indeterminate = ref(false)
const form = reactive({ id: null, code: '', name: '', description: '' })

const permGroups = computed(() => {
  const groups = {}
  for (const p of perms.value) (groups[p.module] = groups[p.module] || []).push(p)
  return Object.entries(groups).map(([module, items]) => ({ module, items }))
})

async function load() {
  loading.value = true
  try {
    roles.value = await http.get('/sys/roles')
    perms.value = await http.get('/sys/permissions')
  } finally { loading.value = false }
}
function openAdd() {
  Object.assign(form, { id: null, code: '', name: '', description: '' })
  editDialog.value = true
}
function openEdit(row) {
  Object.assign(form, { id: row.id, code: row.code, name: row.name, description: row.description })
  editDialog.value = true
}
async function save() {
  if (!form.code || !form.name) return ElMessage.warning('编码与名称必填')
  if (form.id) await http.put(`/sys/roles/${form.id}`, form)
  else await http.post('/sys/roles', form)
  ElMessage.success('保存成功')
  editDialog.value = false
  load()
}
function openPerms(row) {
  current.value = row
  checked.value = [...row.permission_ids]
  syncCheckAll()
  permDialog.value = true
}
function syncCheckAll() {
  const total = perms.value.length
  checkAll.value = checked.value.length === total && total > 0
  indeterminate.value = checked.value.length > 0 && checked.value.length < total
}
function onCheckAll(v) {
  checked.value = v ? perms.value.map((p) => p.id) : []
  indeterminate.value = false
}
function onGroupChange() { syncCheckAll() }
async function savePerms() {
  await http.put(`/sys/roles/${current.value.id}`, { permission_ids: checked.value })
  ElMessage.success('权限已更新')
  permDialog.value = false
  load()
}
async function del(row) {
  await ElMessageBox.confirm(`确认删除角色「${row.name}」？该角色下的用户将失去对应权限，无法恢复。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/sys/roles/${row.id}`)
  ElMessage.success('已删除')
  load()
}
onMounted(load)
</script>

<style scoped>
.perm-group { margin-bottom: 10px; }
.perm-module { font-size: var(--ams-fs-sub); font-weight: 600; color: #606266; margin-bottom: 4px; }
</style>
