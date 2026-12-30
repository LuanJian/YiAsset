<template>
  <div class="page-card">
    <div v-for="n in list" :key="n.id" class="notice-card" @click="open(n)">
      <div class="notice-head">
        <el-tag v-if="n.is_top" size="small" type="danger">置顶</el-tag>
        <span class="title">{{ n.title }}</span>
      </div>
      <div class="muted">{{ n.publisher_name || '管理员' }} · {{ n.created_at }}</div>
      <p class="preview">{{ strip(n.content) }}</p>
    </div>
    <el-empty v-if="!loading && !list.length" description="还没有公告发布，发布后员工端会同步展示" />
    <TablePager v-model="query.page" v-model:size="query.page_size" :total="total" @change="load" />

    <el-dialog v-model="dialog" :title="current?.title" class="dlg-lg">
      <div class="muted" style="margin-bottom: 12px">{{ current?.publisher_name }} · {{ current?.created_at }}</div>
      <div class="content" style="white-space: pre-wrap; line-height: 1.8">{{ current?.content }}</div>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref, reactive } from 'vue'
import http from '../../api'
import TablePager from '../../components/TablePager.vue'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ page: 1, page_size: 30 })
const dialog = ref(false)
const current = ref(null)

async function load() {
  loading.value = true
  try {
    const data = await http.get('/portal/notices', { params: query })
    list.value = data.list
    total.value = data.total
  } finally { loading.value = false }
}
function open(n) {
  current.value = n
  dialog.value = true
}
const strip = (s) => String(s || '').replace(/\s+/g, ' ').slice(0, 80)
onMounted(load)
</script>

<style scoped>
.notice-card { border-bottom: 1px solid #f0f0f0; padding: 14px 4px; cursor: pointer; }
.notice-card:hover .title { color: #409eff; }
.notice-head { display: flex; align-items: center; gap: 8px; }
.title { font-size: var(--ams-fs-lg); font-weight: 600; }
.preview { margin: 6px 0 0; font-size: var(--ams-fs-sub); color: #909399; }
</style>
