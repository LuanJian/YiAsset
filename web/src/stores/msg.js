import { defineStore } from 'pinia'
import http from '../api'

export const useMsgStore = defineStore('msg', {
  state: () => ({ unread: 0, timer: null }),
  actions: {
    async refresh() {
      try {
        const data = await http.get('/messages/unread-count')
        this.unread = data.count
      } catch { /* 忽略 */ }
    },
    startPolling() {
      this.stopPolling()
      this.refresh()
      this.timer = setInterval(() => this.refresh(), 30000)
    },
    stopPolling() {
      if (this.timer) clearInterval(this.timer)
      this.timer = null
      this.unread = 0
    }
  }
})
