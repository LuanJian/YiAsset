<template>
  <div>
    <div class="welcome">
      <div>
        <h2>{{ greeting }}，{{ auth.user?.real_name }}</h2>
        <p>欢迎使用 YiAsset 员工门户，您可以查询资产、提交领用申请，并随时跟踪申请进度。</p>
      </div>
      <el-icon :size="64" class="welcome-icon"><Suitcase /></el-icon>
    </div>

    <el-row :gutter="16" style="margin-top: 16px">
      <el-col :xs="24" :lg="16" style="margin-bottom: 12px">
        <div class="page-card">
          <div class="card-head">
            <h3>我的资产概览</h3>
            <el-button link type="primary" @click="$router.push('/portal/my')">查看全部 →</el-button>
          </div>
          <div class="my-stats">
            <div class="my-stat"><span class="num">{{ myAssets.length }}</span><span class="label">名下资产</span></div>
            <div class="my-stat"><span class="num">{{ myAssets.filter((a) => a.status === 'in_use').length }}</span><span class="label">在用中</span></div>
            <div class="my-stat"><span class="num">{{ myAssets.filter((a) => a.status === 'repair').length }}</span><span class="label">维修中</span></div>
            <div class="my-stat"><span class="num">{{ pendingCount }}</span><span class="label">进行中的申请</span></div>
          </div>
          <el-table v-if="myAssets.length" :data="myAssets.slice(0, 5)" size="small">
            <el-table-column prop="asset_no" label="编号" width="110" />
            <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
            <el-table-column prop="category_name" label="分类" width="90" />
            <el-table-column label="状态" width="84">
              <template #default="{ row }"><StatusTag size="small" :value="row.status" :text-map="ASSET_STATUS" :tag-map="ASSET_STATUS_TAG" /></template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="您名下暂无资产，可前往「资产查询」申请领用" :image-size="80" />
        </div>
      </el-col>
      <el-col :xs="24" :lg="8">
        <div class="page-card">
          <div class="card-head">
            <h3>通知公告</h3>
            <el-button link type="primary" @click="$router.push('/portal/notices')">更多 →</el-button>
          </div>
          <div v-for="n in notices" :key="n.id" class="notice-item" @click="$router.push('/portal/notices')">
            <el-tag v-if="n.is_top" size="small" type="danger">置顶</el-tag>
            <span class="notice-title">{{ n.title }}</span>
            <div class="muted">{{ n.created_at?.slice(0, 10) }}</div>
          </div>
          <el-empty v-if="!notices.length" description="还没有公告发布，发布后员工端会同步展示" :image-size="60" />
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import http from '../../api'
import { useAuthStore } from '../../stores/auth'
import { ASSET_STATUS, ASSET_STATUS_TAG } from '../../utils/status'
import StatusTag from '../../components/StatusTag.vue'

const auth = useAuthStore()
const myAssets = ref([])
const notices = ref([])
const pendingCount = ref(0)

const greeting = computed(() => {
  const h = new Date().getHours()
  return h < 12 ? '上午好' : h < 18 ? '下午好' : '晚上好'
})

onMounted(async () => {
  const [assets, ns, apps] = await Promise.all([
    http.get('/portal/my-assets'),
    http.get('/portal/notices', { params: { page: 1, page_size: 5 } }),
    http.get('/portal/my-applications', { params: { page: 1, page_size: 200 } })
  ])
  myAssets.value = assets
  notices.value = ns.list
  pendingCount.value = apps.list.filter((a) => ['pending', 'approved', 'repairing'].includes(a.status)).length
})
</script>

<style scoped>
.welcome { background: linear-gradient(120deg, #409eff, #2f6fd3); color: #fff; border-radius: 10px; padding: 26px 30px; display: flex; justify-content: space-between; align-items: center; }
.welcome h2 { margin: 0 0 6px; font-size: var(--ams-fs-stat-sm); font-weight: 600; }
.welcome p { margin: 0; opacity: 0.85; font-size: var(--ams-fs-md); }
.welcome-icon { opacity: 0.4; }
.card-head { display: flex; justify-content: space-between; align-items: center; }
.card-head h3 { margin: 0 0 10px; font-size: var(--ams-fs-lg); }
.my-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 14px; }
@media (max-width: 768px) {
  .welcome { padding: 18px; flex-direction: column; align-items: flex-start; gap: 8px; }
  .welcome-icon { display: none; }
  .my-stats { grid-template-columns: repeat(2, 1fr); }
}
.my-stat { background: #f5f7fa; border-radius: 8px; padding: 12px; text-align: center; display: flex; flex-direction: column; }
.my-stat .num { font-size: var(--ams-fs-stat-sm); font-weight: 600; color: #409eff; }
.my-stat .label { font-size: var(--ams-fs-sm); color: #909399; }
.notice-item { padding: 10px 0; border-bottom: 1px dashed #f0f0f0; cursor: pointer; }
.notice-item:hover .notice-title { color: #409eff; }
.notice-title { margin-left: 6px; font-size: var(--ams-fs-sub); }
</style>
