import { defineStore } from 'pinia'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('ams_token') || '',
    user: JSON.parse(localStorage.getItem('ams_user') || 'null')
  }),
  getters: {
    isLogin: (s) => !!s.token,
    roleCode: (s) => s.user?.role_code || '',
    perms: (s) => s.user?.permissions || [],
    homePath: (s) => {
      const role = s.user?.role_code
      if (role === 'sys_admin') return '/system/dashboard'
      if (role === 'asset_admin') return '/admin/dashboard'
      return '/portal'
    }
  },
  actions: {
    setUser(token, user) {
      this.token = token
      this.user = user
      localStorage.setItem('ams_token', token)
      localStorage.setItem('ams_user', JSON.stringify(user))
    },
    hasPerm(code) {
      return this.roleCode === 'sys_admin' || this.perms.includes(code)
    },
    logout() {
      const token = this.token
      if (token) {
        // 通知后端吊销令牌并清除上传文件访问 Cookie（失败不影响本地退出）
        fetch('/api/auth/logout', { method: 'POST', headers: { Authorization: `Bearer ${token}` }, keepalive: true }).catch(() => {})
      }
      this.token = ''
      this.user = null
      localStorage.removeItem('ams_token')
      localStorage.removeItem('ams_user')
    }
  }
})
