<template>
  <div :class="{ 'page-card': !embedded }">
    <div class="toolbar">
      <el-button type="primary" @click="openAdd(null)"><el-icon><Plus /></el-icon>新增根部门</el-button>
      <span class="muted">提示：在部门行的操作里可新增下级部门</span>
    </div>
    <el-card shadow="never" class="settings-table">
      <el-table :data="tree" row-key="id" default-expand-all v-loading="loading">
        <el-table-column prop="name" label="部门名称" min-width="200" />
        <el-table-column prop="leader" label="负责人" width="100" show-overflow-tooltip />
        <el-table-column prop="sort" label="排序" width="60" />
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <StatusTag :value="!!row.status" :text-map="ENABLE_STATUS" :tag-map="ENABLE_STATUS_TAG" />
          </template>
        </el-table-column>
        <el-table-column prop="user_count" label="在职人数" width="90" />
        <el-table-column prop="asset_count" label="资产数" width="85" />
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button size="small" type="primary" plain @click="openAdd(row.id)">新增下级</el-button>
              <el-button size="small" @click="openEdit(row)">编辑</el-button>
              <el-button size="small" type="danger" plain @click="del(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialog" :title="form.id ? '编辑部门' : '新增部门'" class="dlg-md">
      <el-form :model="form" label-width="90px">
        <el-form-item label="上级部门">
          <el-tree-select v-model="form.parent_id" :data="parentOptions" check-strictly clearable placeholder="不选则为根部门" style="width: 100%" />
        </el-form-item>
        <el-form-item label="部门名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="负责人姓名"><el-input v-model="form.leader" placeholder="仅作展示的负责人姓名" /></el-form-item>
        <el-form-item label="审批负责人">
          <el-select v-model="form.leader_user_id" filterable clearable style="width: 100%"
            placeholder="选择本部门用户，多级审批开启后负责本部门申请的部门级审批">
            <el-option v-for="u in userOptions" :key="u.id" :label="`${u.real_name}（${u.dept_name || ''}）`" :value="u.id" />
          </el-select>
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
defineProps({ embedded: { type: Boolean, default: false } })
import { onMounted, ref, computed, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import StatusTag from '../../components/StatusTag.vue'
import { ENABLE_STATUS, ENABLE_STATUS_TAG } from '../../utils/status'

const tree = ref([])
const loading = ref(false)
const dialog = ref(false)
const form = reactive({ id: null, parent_id: null, name: '', leader: '', leader_user_id: null, sort: 0, statusBool: true })
const userOptions = ref([])

async function load() {
  loading.value = true
  try {
    tree.value = await http.get('/sys/depts')
    http.get('/sys/users/options').then((d) => (userOptions.value = d))
  } finally { loading.value = false }
}

/** 上级部门可选：排除自己及其子孙（避免环） */
const parentOptions = computed(() => {
  const options = []
  const walk = (nodes) => {
    for (const n of nodes) {
      if (n.id !== form.id) {
        options.push({ value: n.id, label: n.name, children: undefined })
        walk(n.children || [])
      }
    }
  }
  walk(tree.value)
  return options
})

function openAdd(parentId) {
  Object.assign(form, { id: null, parent_id: parentId, name: '', leader: '', leader_user_id: null, sort: 0, statusBool: true })
  dialog.value = true
}
function openEdit(row) {
  Object.assign(form, { id: row.id, parent_id: row.parent_id, name: row.name, leader: row.leader, leader_user_id: row.leader_user_id, sort: row.sort, statusBool: !!row.status })
  dialog.value = true
}
async function save() {
  if (!form.name) return ElMessage.warning('请填写部门名称')
  const body = { name: form.name, parent_id: form.parent_id, leader: form.leader, leader_user_id: form.leader_user_id, sort: form.sort, status: form.statusBool ? 1 : 0 }
  if (form.id) await http.put(`/sys/depts/${form.id}`, body)
  else await http.post('/sys/depts', body)
  ElMessage.success('保存成功')
  dialog.value = false
  load()
}
async function del(row) {
  await ElMessageBox.confirm(`确认删除部门「${row.name}」？删除后无法恢复；部门下仍有员工或资产时会被后端拦截。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/sys/depts/${row.id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>
