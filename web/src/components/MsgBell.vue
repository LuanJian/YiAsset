<template>
  <el-badge :value="store.unread" :hidden="!store.unread" :max="99">
    <el-dropdown trigger="click" @visible-change="onOpen">
      <el-icon :size="18" style="cursor: pointer; margin-top: 4px"><Bell /></el-icon>
      <template #dropdown>
        <el-dropdown-menu class="msg-menu">
          <div class="msg-head">
            <span>未读消息 {{ store.unread }}</span>
            <el-link type="primary" :underline="false" @click="readAll">全部已读</el-link>
          </div>
          <el-scrollbar max-height="300px">
            <div v-for="m in list" :key="m.id" class="msg-item" :class="{ unread: !m.is_read }" @click="read(m)">
              <div class="msg-title">{{ m.title }}</div>
              <div class="msg-content">{{ m.content }}</div>
              <div class="msg-time">{{ m.created_at }}</div>
            </div>
            <el-empty v-if="!list.length" description="暂无新消息，有审批或工单进展时会在这里提醒你" :image-size="60" />
          </el-scrollbar>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
  </el-badge>
</template>

<script setup>
import { ref } from 'vue'
import http from '../api'
import { useMsgStore } from '../stores/msg'

const store = useMsgStore()
const list = ref([])

async function onOpen(open) {
  if (open) {
    const data = await http.get('/messages', { params: { page: 1, page_size: 20 } })
    list.value = data.list
  }
}
async function read(m) {
  if (!m.is_read) {
    await http.put(`/messages/${m.id}/read`)
    m.is_read = 1
    store.refresh()
  }
}
async function readAll() {
  await http.put('/messages/read-all')
  list.value = list.value.map((m) => ({ ...m, is_read: 1 }))
  store.refresh()
}
</script>

<style scoped>
.msg-head { display: flex; justify-content: space-between; align-items: center; padding: 4px 14px; border-bottom: 1px solid #ebeef5; }
.msg-item { padding: 8px 14px; cursor: pointer; border-bottom: 1px dashed #f0f0f0; }
.msg-item:hover { background: #f5f7fa; }
.msg-item.unread .msg-title::before { content: '●'; color: #f56c6c; margin-right: 6px; font-size: var(--ams-fs-xs); }
.msg-title { font-size: var(--ams-fs-md); font-weight: 500; color: #303133; }
.msg-content { font-size: var(--ams-fs-sm); color: #909399; margin: 2px 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 300px; }
.msg-time { font-size: var(--ams-fs-xs); color: #c0c4cc; }
</style>
