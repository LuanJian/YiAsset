<template>
  <el-dialog v-model="visible" title="个人中心" class="dlg-md">
    <el-tabs>
      <el-tab-pane label="基本资料">
        <el-form :model="form" label-width="80px" style="max-width: 420px">
          <el-form-item label="用户名"><el-input :model-value="auth.user?.username" disabled /></el-form-item>
          <el-form-item label="姓名"><el-input v-model="form.real_name" /></el-form-item>
          <el-form-item label="邮箱"><el-input v-model="form.email" /></el-form-item>
          <el-form-item label="手机号"><el-input v-model="form.phone" /></el-form-item>
          <el-form-item>
            <el-button type="primary" @click="saveProfile">保存资料</el-button>
          </el-form-item>
        </el-form>
      </el-tab-pane>
      <el-tab-pane label="修改密码">
        <el-form :model="pwd" label-width="80px" style="max-width: 420px">
          <el-form-item label="原密码"><el-input v-model="pwd.old_password" type="password" show-password /></el-form-item>
          <el-form-item label="新密码">
            <el-input v-model="pwd.new_password" type="password" show-password placeholder="至少 8 位，含字母和数字" />
          </el-form-item>
          <el-form-item label="确认密码"><el-input v-model="pwd.confirm" type="password" show-password /></el-form-item>
          <el-form-item>
            <el-button type="primary" @click="savePwd">修改密码</el-button>
          </el-form-item>
        </el-form>
      </el-tab-pane>
    </el-tabs>
  </el-dialog>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const visible = defineModel({ type: Boolean, default: false })
const form = reactive({ real_name: auth.user?.real_name, email: auth.user?.email, phone: auth.user?.phone })
const pwd = reactive({ old_password: '', new_password: '', confirm: '' })

async function saveProfile() {
  await http.put('/auth/profile', form)
  ElMessage.success('资料已更新')
  const me = await http.get('/auth/me')
  auth.setUser(auth.token, me)
  visible.value = false
}
async function savePwd() {
  if (pwd.new_password !== pwd.confirm) return ElMessage.error('两次输入的新密码不一致')
  await http.put('/auth/password', { old_password: pwd.old_password, new_password: pwd.new_password })
  ElMessage.success('密码修改成功，请使用新密码重新登录')
  visible.value = false
  auth.logout()
  setTimeout(() => (location.href = '/login'), 800)
}
</script>
