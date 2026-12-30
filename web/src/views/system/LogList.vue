<template>
  <div :class="{ 'page-card': !embedded }">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="用户 / 路径 / 详情" style="width: 220px" clearable @keyup.enter="load(1)" />
      <el-select v-model="query.module" placeholder="模块" style="width: 140px" clearable>
        <el-option v-for="m in modules" :key="m" :label="m" :value="m" />
      </el-select>
      <el-select v-model="query.action" placeholder="类型" style="width: 130px" clearable @change="load(1)">
        <el-option label="写操作" value="WRITE" />
        <el-option label="登录成功" value="LOGIN" />
        <el-option label="登录失败" value="LOGIN_FAIL" />
      </el-select>
      <el-button type="primary" @click="load(1)"><el-icon><Search /></el-icon>查询</el-button>
      <div class="spacer" />
      <el-button @click="exportLogs"><el-icon><Download /></el-icon>导出 Excel</el-button>
    </div>
    <el-card shadow="never" class="settings-table">
      <el-table :data="list" v-loading="loading">
        <el-table-column prop="created_at" label="时间" width="165" />
        <el-table-column prop="username" label="操作人" width="100" show-overflow-tooltip />
        <el-table-column prop="module" label="模块" width="100" show-overflow-tooltip>
          <template #default="{ row }"><el-tag size="small">{{ row.module }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="method" label="方法" width="70" v-if="!bp.mobile" />
        <el-table-column label="类型" width="80">
          <template #default="{ row }">
            <el-tag v-if="row.action === 'LOGIN'" size="small" type="success">登录</el-tag>
            <el-tag v-else-if="row.action === 'LOGIN_FAIL'" size="small" type="danger">登录失败</el-tag>
            <el-tag v-else size="small" type="info">{{ row.action }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="path" label="接口路径" min-width="200" show-overflow-tooltip />
        <el-table-column prop="detail" label="请求内容" min-width="240" show-overflow-tooltip v-if="!bp.mobile" />
        <el-table-column prop="ip" label="IP" width="120" v-if="!bp.mobile" />
      </el-table>
      <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />
    </el-card>
  </div>
</template>

<script setup>
defineProps({ embedded: { type: Boolean, default: false } })
import { bp } from '../../composables/useBreakpoint'
import { onMounted, ref, reactive } from 'vue'
import http from '../../api'
import TablePager from '../../components/TablePager.vue'

const modules = ['认证', '员工端', '资产台账', '领用管理', '转移调拨', '维修工单', '归还验收', '报废管理', '采购管理', '资产盘点', '数据看板', '消息通知', '系统管理']
const list = ref([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ keyword: '', module: null, action: null, page: 1, page_size: 30 })

async function load(page) {
  if (page) query.page = page
  loading.value = true
  try {
    const data = await http.get('/sys/logs', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
async function exportLogs() {
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) if (v && k !== 'page' && k !== 'page_size') params.set(k, v)
  const blob = await http.get(`/sys/logs/export?${params.toString()}`, { responseType: 'blob' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '操作日志.xlsx'
  a.click()
  URL.revokeObjectURL(url)
}
onMounted(load)
</script>
