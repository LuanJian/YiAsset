<template>
  <div>
    <StatCards :items="cards" />

    <el-row :gutter="16">
      <el-col :span="8">
        <div class="page-card">
          <h3 class="chart-title">资产状态分布</h3>
          <div ref="statusChart" class="chart" />
        </div>
      </el-col>
      <el-col :span="8">
        <div class="page-card">
          <h3 class="chart-title">分类占比（未报废）</h3>
          <div ref="catChart" class="chart" />
        </div>
      </el-col>
      <el-col :span="8">
        <div class="page-card">
          <h3 class="chart-title">近 7 天申请趋势</h3>
          <div ref="trendChart" class="chart" />
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px">
      <el-col :span="12">
        <div class="page-card">
          <h3 class="chart-title">待办事项</h3>
          <div class="todo-grid">
            <div v-for="t in todoList" :key="t.label" class="todo-item" :class="{ warn: t.count > 0 }" @click="$router.push(t.path)">
              <span class="todo-num">{{ t.count }}</span>
              <span>{{ t.label }}</span>
            </div>
          </div>
        </div>
      </el-col>
      <el-col :span="12">
        <div class="page-card">
          <h3 class="chart-title">系统概况</h3>
          <el-descriptions :column="2" border>
            <el-descriptions-item label="资产总数">{{ stats.total }} 件</el-descriptions-item>
            <el-descriptions-item label="资产总价值（未报废）">￥{{ stats.total_value }}</el-descriptions-item>
            <el-descriptions-item label="在职用户">{{ stats.user_count }} 人</el-descriptions-item>
            <el-descriptions-item label="部门数">{{ stats.dept_count }} 个</el-descriptions-item>
            <el-descriptions-item label="今日操作日志">{{ stats.log_today }} 条</el-descriptions-item>
          </el-descriptions>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { onMounted, ref, computed } from 'vue'
import * as echarts from 'echarts'
import http from '../../api'
import StatCards from '../../components/StatCards.vue'
import { ASSET_STATUS, ASSET_STATUS_TAG } from '../../utils/status'

const stats = ref({ status_count: {}, category_dist: [], trend: [], todos: {} })
const statusChart = ref()
const catChart = ref()
const trendChart = ref()

const cards = computed(() => {
  const sc = stats.value.status_count || {}
  return [
    { label: '资产总数', value: stats.value.total, icon: 'Box', color: '#409eff' },
    { label: '在库', value: sc.in_stock || 0, icon: 'House', color: '#67c23a' },
    { label: '在用', value: sc.in_use || 0, icon: 'User', color: '#3aa1ff' },
    { label: '维修中', value: sc.repair || 0, icon: 'Tools', color: '#e6a23c' },
    { label: '待归还验收', value: sc.return_pending || 0, icon: 'Back', color: '#909399' },
    { label: '已报废', value: sc.scrapped || 0, icon: 'Delete', color: '#f56c6c' }
  ]
})

const todoList = computed(() => {
  const t = stats.value.todos || {}
  return [
    { label: '待审批领用', count: t.borrow_pending, path: '/admin/borrows' },
    { label: '待发放资产', count: t.borrow_issuing, path: '/admin/borrows' },
    { label: '转移待审批', count: t.transfer_pending, path: '/admin/transfers' },
    { label: '维修待受理', count: t.repair_pending, path: '/admin/repairs' },
    { label: '归还待验收', count: t.return_pending, path: '/admin/returns' },
    { label: '盘点进行中', count: t.inventory_doing, path: '/admin/inventory' }
  ]
})

function renderPie(el, data, colors) {
  echarts.init(el).setOption({
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, itemWidth: 12, itemHeight: 12, textStyle: { fontSize: 12 } },
    series: [{
      type: 'pie', radius: ['40%', '65%'], center: ['50%', '44%'],
      label: { fontSize: 12, formatter: '{b}: {c}' },
      data
    }],
    color: colors
  })
}

onMounted(async () => {
  stats.value = await http.get('/dashboard/stats')
  const sc = stats.value.status_count || {}
  renderPie(statusChart.value,
    Object.keys(ASSET_STATUS).filter((k) => sc[k]).map((k) => ({ name: ASSET_STATUS[k], value: sc[k] })),
    ['#67c23a', '#3aa1ff', '#e6a23c', '#909399', '#f56c6c'])
  renderPie(catChart.value, stats.value.category_dist.map((c) => ({ name: c.name, value: c.c })), ['#409eff', '#67c23a', '#e6a23c', '#f56c6c', '#909399', '#3aa1ff', '#c0c4cc', '#9254de'])

  const tr = stats.value.trend || []
  echarts.init(trendChart.value).setOption({
    tooltip: { trigger: 'axis' },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    grid: { top: 20, left: 36, right: 16, bottom: 44 },
    xAxis: { type: 'category', data: tr.map((x) => x.date) },
    yAxis: { type: 'value', minInterval: 1 },
    series: [
      { name: '领用', type: 'line', smooth: true, data: tr.map((x) => x.borrow) },
      { name: '转移', type: 'line', smooth: true, data: tr.map((x) => x.transfer) },
      { name: '维修', type: 'line', smooth: true, data: tr.map((x) => x.repair) },
      { name: '归还', type: 'line', smooth: true, data: tr.map((x) => x.return) }
    ]
  })
})
</script>

<style scoped>
.chart { height: 260px; }
.chart-title { margin: 0 0 10px; font-size: var(--ams-fs-lg); font-weight: 600; }
.todo-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.todo-item { background: #f5f7fa; border-radius: 8px; padding: 14px; display: flex; flex-direction: column; cursor: pointer; }
.todo-item:hover { background: #ecf5ff; }
.todo-item.warn .todo-num { color: #f56c6c; }
.todo-num { font-size: var(--ams-fs-stat-sm); font-weight: 600; }
</style>
