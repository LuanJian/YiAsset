<template>
  <div :class="{ 'page-card': !embedded }">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="用户名 / 姓名 / 工号" style="width: 220px" clearable @keyup.enter="load(1)" />
      <el-select v-model="query.dept_id" placeholder="部门" style="width: 150px" clearable>
        <el-option v-for="d in deptOptions" :key="d.id" :label="d.label" :value="d.id" />
      </el-select>
      <el-select v-model="query.role_id" placeholder="角色" style="width: 130px" clearable>
        <el-option v-for="r2 in roles" :key="r2.id" :label="r2.name" :value="r2.id" />
      </el-select>
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <div class="spacer" />
      <el-button @click="downloadTemplate"><el-icon><Download /></el-icon>导入模板</el-button>
      <el-upload :show-file-list="false" accept=".xlsx" :auto-upload="false" :on-change="onImportFile">
        <el-button type="success" plain><el-icon><Upload /></el-icon>批量导入</el-button>
      </el-upload>
      <el-button type="primary" @click="openAdd"><el-icon><Plus /></el-icon>新增用户</el-button>
    </div>
    <el-card shadow="never" class="settings-table">
      <el-table :data="list" v-loading="loading">
        <el-table-column prop="username" label="用户名" width="100"  show-overflow-tooltip/>
        <el-table-column prop="real_name" label="姓名" width="90" />
        <el-table-column prop="employee_no" label="工号" width="75" v-if="!bp.mobile" />
        <el-table-column prop="dept_name" label="部门" width="80"  show-overflow-tooltip/>
        <el-table-column prop="role_name" label="角色" width="100" show-overflow-tooltip>
          <template #default="{ row }">
            <el-tag :type="ROLE_TAG[row.role_code] || 'info'">{{ row.role_name }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="email" label="邮箱" min-width="130" show-overflow-tooltip v-if="!bp.mobile" />
        <el-table-column prop="phone" label="手机号" width="120" />
        <el-table-column label="状态" width="74">
          <template #default="{ row }">
            <el-switch :model-value="!!row.status" @change="toggle(row)" />
          </template>
        </el-table-column>
        <el-table-column prop="last_login_at" label="最后登录" width="165" v-if="!bp.mobile" />
        <el-table-column label="操作" width="204" fixed="right">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button size="small" @click="openEdit(row)">编辑</el-button>
              <el-button size="small" @click="openReset(row)">重置密码</el-button>
              <el-button size="small" type="danger" plain @click="del(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>
      <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />
    </el-card>

    <el-dialog v-model="dialog" :title="form.id ? '编辑用户' : '新增用户'" class="dlg-lg">
      <el-form :model="form" label-width="90px">
        <el-form-item label="用户名"><el-input v-model="form.username" :disabled="!!form.id" /></el-form-item>
        <el-form-item v-if="!form.id" label="初始密码">
          <el-input v-model="form.password" type="password" show-password placeholder="至少 8 位，含字母和数字" />
        </el-form-item>
        <el-form-item label="姓名"><el-input v-model="form.real_name" /></el-form-item>
        <el-form-item label="工号"><el-input v-model="form.employee_no" /></el-form-item>
        <el-form-item label="部门">
          <el-tree-select v-model="form.dept_id" :data="deptTree" check-strictly clearable style="width: 100%" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.role_id" style="width: 100%">
            <el-option v-for="r2 in roles" :key="r2.id" :label="r2.name" :value="r2.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="邮箱"><el-input v-model="form.email" /></el-form-item>
        <el-form-item label="手机号"><el-input v-model="form.phone" /></el-form-item>
        <el-form-item v-if="isAssetAdminRole" label="分管部门">
          <el-tree-select v-model="form.managed_list" :data="deptTree" multiple show-checkbox check-strictly
            style="width: 100%" placeholder="留空表示分管全部部门（仅对资产管理员生效）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resetVisible" title="重置密码" class="dlg-sm">
      <el-form label-width="90px">
        <el-form-item label="用户">{{ resetUser?.real_name }}（{{ resetUser?.username }}）</el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="resetPwd" type="password" show-password placeholder="至少 8 位，含字母和数字" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetVisible = false">取消</el-button>
        <el-button type="primary" @click="doReset">确认重置</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
defineProps({ embedded: { type: Boolean, default: false } })
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import TablePager from '../../components/TablePager.vue'
import { ROLE_TAG } from '../../utils/status'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const roles = ref([])
const deptTree = ref([])
const deptOptions = ref([])
const dialog = ref(false)
const resetVisible = ref(false)
const resetUser = ref(null)
const resetPwd = ref('')
const query = reactive({ keyword: '', dept_id: null, role_id: null, page: 1, page_size: 30 })
const form = reactive({ id: null, username: '', password: '', real_name: '', employee_no: '', dept_id: null, role_id: null, email: '', phone: '' })

const isAssetAdminRole = computed(() => {
  const r2 = roles.value.find((x) => x.id === form.role_id)
  return r2?.code === 'asset_admin'
})

async function downloadTemplate() {
  const blob = await http.get('/sys/users/import-template', { responseType: 'blob' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '用户导入模板.xlsx'
  a.click()
  URL.revokeObjectURL(url)
}
async function onImportFile(file) {
  const fd = new FormData()
  fd.append('file', file.raw)
  const result = await http.post('/sys/users/import', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
  const errHtml = result.errors.length
    ? `<br><br><div style="color:#f56c6c">${result.errors.map(esc).join('<br>')}</div>`
    : ''
  ElMessageBox.alert(`成功导入 ${result.success} 个账号${errHtml}`, '导入结果', { dangerouslyUseHTMLString: true })
  load()
}

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/sys/users', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
async function loadMeta() {
  const [r, d] = await Promise.all([http.get('/sys/roles'), http.get('/sys/depts')])
  roles.value = r
  deptTree.value = d
  deptOptions.value = []
  const walk = (nodes) => { for (const n of nodes) { deptOptions.value.push({ id: n.id, label: n.name }); walk(n.children || []) } }
  walk(d)
}
function openAdd() {
  Object.assign(form, { id: null, username: '', password: '', real_name: '', employee_no: '', dept_id: null, role_id: null, email: '', phone: '', managed_list: [] })
  dialog.value = true
}
function openEdit(row) {
  Object.assign(form, { id: row.id, username: row.username, password: '', real_name: row.real_name, employee_no: row.employee_no, dept_id: row.dept_id, role_id: row.role_id, email: row.email, phone: row.phone, managed_list: row.managed_dept_ids ? String(row.managed_dept_ids).split(',').map(Number) : [] })
  dialog.value = true
}
async function save() {
  if (!form.username || !form.real_name || !form.role_id) return ElMessage.warning('用户名、姓名、角色为必填')
  if (form.id) {
    const { password, managed_list, ...body } = form
    body.managed_dept_ids = managed_list.join(',')
    await http.put(`/sys/users/${form.id}`, body)
  } else {
    await http.post('/sys/users', form)
  }
  ElMessage.success('保存成功')
  dialog.value = false
  load()
}
async function toggle(row) {
  await http.put(`/sys/users/${row.id}`, { status: row.status ? 0 : 1 })
  ElMessage.success(row.status ? '已禁用' : '已启用')
  load()
}
function openReset(row) {
  resetUser.value = row
  resetPwd.value = ''
  resetVisible.value = true
}
async function doReset() {
  if (!resetPwd.value) return ElMessage.warning('请输入新密码')
  await http.put(`/sys/users/${resetUser.value.id}/reset-password`, { password: resetPwd.value })
  ElMessage.success('密码已重置')
  resetVisible.value = false
}
async function del(row) {
  await ElMessageBox.confirm(`确认删除用户「${row.real_name}（${row.username}）」？删除后该账号无法登录，关联记录保留，无法恢复。`, '删除确认', { type: 'warning', confirmButtonText: '确认删除' })
  await http.delete(`/sys/users/${row.id}`)
  ElMessage.success('已删除')
  load()
}
onMounted(() => { load(); loadMeta() })
</script>
