<template>
  <div class="login-page">
    <div class="login-card">
      <div class="brand">
        <el-icon :size="34" color="#409eff"><Box /></el-icon>
        <h2>YiAsset 企业资产管理系统</h2>
        <p>固定资产全生命周期统一管理 · YiDesk 姊妹项目</p>
      </div>
      <el-form :model="form" @keyup.enter="submit">
        <el-form-item>
          <el-input v-model="form.username" size="large" placeholder="用户名">
            <template #prefix><el-icon><User /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-form-item>
          <el-input v-model="form.password" size="large" type="password" show-password placeholder="密码">
            <template #prefix><el-icon><Lock /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-button type="primary" size="large" style="width: 100%" :loading="loading" @click="submit">登 录</el-button>
      </el-form>
      <div class="tips">
        <div>演示账号（密码均为 123456）：</div>
        <div>系统管理员 admin · 资产管理员 assetmgr · 员工 zhangsan</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import http from '../api'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const form = reactive({ username: '', password: '' })
const loading = ref(false)

async function submit() {
  if (!form.username || !form.password) return ElMessage.warning('请输入用户名和密码')
  loading.value = true
  try {
    const data = await http.post('/auth/login', form)
    auth.setUser(data.token, data.user)
    router.push(auth.homePath)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  height: 100vh; display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #1f3f77 0%, #2f6fd3 55%, #56a0f5 100%);
}
.login-card { width: min(380px, 92vw); background: #fff; border-radius: 12px; padding: 36px 36px 26px; box-shadow: 0 12px 40px rgba(0, 21, 41, 0.3); }
.brand { text-align: center; margin-bottom: 26px; }
.brand h2 { margin: 8px 0 4px; font-size: var(--ams-fs-stat-sm); font-weight: 600; }
.brand p { margin: 0; color: #909399; font-size: var(--ams-fs-sm); }
.tips { margin-top: 18px; font-size: var(--ams-fs-sm); color: #909399; text-align: center; line-height: 1.8; }
</style>
