import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({ baseURL: '/api', timeout: 30000 })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('ams_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (resp) => {
    if (resp.config.responseType === 'blob') return resp.data
    const { code, msg, data } = resp.data
    if (code !== 0) {
      ElMessage.error(msg || '操作失败')
      return Promise.reject(new Error(msg))
    }
    return data
  },
  (err) => {
    const status = err.response?.status
    const msg = err.response?.data?.msg || err.message
    if (status === 401) {
      localStorage.removeItem('ams_token')
      localStorage.removeItem('ams_user')
      if (!location.pathname.startsWith('/login')) location.href = '/login'
    } else {
      ElMessage.error(msg)
    }
    return Promise.reject(err)
  }
)

export default http
