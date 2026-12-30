<template>
  <div>
    <StatCards :items="cards" />

    <el-row :gutter="16">
      <el-col :span="14">
        <div class="page-card">
          <div class="sec-head">
            <h3>部门资产统计</h3>
            <el-button size="small" @click="exportDept"><el-icon><Download /></el-icon>导出 Excel</el-button>
          </div>
          <el-table :data="deptStats" size="small">
            <template #empty>
              <el-empty :description="'暂无部门资产数据'" :image-size="80" />
            </template>
            <el-table-column prop="dept" label="部门" min-width="110" fixed />
            <el-table-column label="在库" width="70"><template #default="{ row }">{{ row.在库 }}</template></el-table-column>
            <el-table-column label="在用" width="70"><template #default="{ row }">{{ row.在用 }}</template></el-table-column>
            <el-table-column label="维修中" width="70"><template #default="{ row }">{{ row.维修中 }}</template></el-table-column>
            <el-table-column label="已报废" width="70"><template #default="{ row }">{{ row.已报废 }}</template></el-table-column>
            <el-table-column label="合计" width="70"><template #default="{ row }"><b>{{ row.合计 }}</b></template></el-table-column>
            <el-table-column label="资产总值(元)" width="120">
              <template #default="{ row }">￥{{ row.资产总值 }}</template>
            </el-table-column>
          </el-table>
        </div>
      </el-col>
      <el-col :span="10">
        <div class="page-card">
          <h3 class="chart-title">维修费用 TOP10</h3>
          <div ref="repairChart" class="chart" />
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="16" style="margin-top: 16px">
      <el-col :xs="24" :lg="12">
        <div class="page-card">
          <h3 class="chart-title">资产增长趋势（近 12 月入库）</h3>
          <div ref="growthChart" class="chart" />
        </div>
      </el-col>
      <el-col :xs="24" :lg="12">
        <div class="page-card">
          <h3 class="chart-title">折旧趋势（近 12 月月末）</h3>
          <div ref="depChart" class="chart" />
        </div>
      </el-col>
    </el-row>

    <div class="page-card" style="margin-top: 16px">
      <div class="sec-head">
        <h3>保修临期/已过保清单（30 天内到期自动提醒，可安排检修或续保）</h3>
        <span class="muted">临期 {{ warranty.expiring_30d }} 项 · 已过保 {{ warranty.expired }} 项</span>
      </div>
      <el-table :data="warranty.list" size="small" max-height="280">
        <template #empty>
          <el-empty :description="'暂无保修临期或已过保资产'" :image-size="80" />
        </template>
        <el-table-column prop="asset_no" label="资产编号" width="110" />
        <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
        <el-table-column prop="category_name" label="分类" width="90" />
        <el-table-column prop="owner_name" label="使用人" width="84">
          <template #default="{ row }">{{ row.owner_name || '-' }}</template>
        </el-table-column>
        <el-table-column prop="warranty_until" label="保修截止" width="110" />
        <el-table-column label="剩余" width="85">
          <template #default="{ row }">
            <el-tag v-if="row.days_left < 0" size="small" type="info">已过保 {{ -row.days_left }} 天</el-tag>
            <el-tag v-else size="small" type="warning">{{ row.days_left }} 天</el-tag>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="page-card" style="margin-top: 16px">
      <div class="sec-head">
        <h3>闲置资产清单（在库超 {{ idle.idle_days }} 天，防重复采购）</h3>
        <el-select v-model="idleDays" size="small" style="width: 150px" @change="loadIdle">
          <el-option v-for="d in [30, 60, 90, 180]" :key="d" :label="`超过 ${d} 天`" :value="d" />
        </el-select>
      </div>
      <el-table :data="idle.list" size="small" max-height="320">
        <template #empty>
          <el-empty :description="'当前没有超过设定天数的闲置资产'" :image-size="80" />
        </template>
        <el-table-column prop="asset_no" label="资产编号" width="110" />
        <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
        <el-table-column prop="category_name" label="分类" width="90" />
        <el-table-column prop="dept_name" label="部门" width="84">
          <template #default="{ row }">{{ row.dept_name || '-' }}</template>
        </el-table-column>
        <el-table-column prop="area_name" label="存放区域" width="105">
          <template #default="{ row }">{{ row.area_name || '-' }}</template>
        </el-table-column>
        <el-table-column label="闲置天数" width="90">
          <template #default="{ row }"><el-tag size="small" type="warning">{{ row.idle_days }} 天</el-tag></template>
        </el-table-column>
        <el-table-column label="价值" width="95">
          <template #default="{ row }">{{ row.price != null ? '￥' + row.price : '-' }}</template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref, computed } from 'vue'
import * as echarts from 'echarts'
import http from '../../api'
import StatCards from '../../components/StatCards.vue'

const deptStats = ref([])
const repairStats = ref({ total_cost: 0, total_orders: 0, top_assets: [] })
const depTrend = ref([])
const repairChart = ref()
const growthChart = ref()
const depChart = ref()
const idle = ref({ idle_days: 90, total: 0, total_value: 0, list: [] })
const idleDays = ref(90)
const warranty = ref({ expiring_30d: 0, expired: 0, list: [] })

async function loadIdle() {
  idle.value = await http.get('/reports/idle-assets', { params: { days: idleDays.value } })
}

const latest = computed(() => ({
  dep: depTrend.value[depTrend.value.length - 1] || { price: 0, accumulated: 0, net_value: 0 }
}))

const cards = computed(() => [
  { label: `维修总费用（${repairStats.value.total_orders} 单）`, value: `￥${repairStats.value.total_cost}`, color: '#e6a23c', icon: 'Tools' },
  { label: '资产原值（本月末）', value: `￥${latest.value.dep.price}`, color: '#409eff', icon: 'Coin' },
  { label: '累计折旧（本月末）', value: `￥${latest.value.dep.accumulated}`, color: '#909399', icon: 'Minus' },
  { label: '资产净值（本月末）', value: `￥${latest.value.dep.net_value}`, color: '#67c23a', icon: 'Wallet' },
  { label: `闲置资产（在库超 ${idle.value.idle_days} 天 / ￥${idle.value.total_value}）`, value: idle.value.total, color: '#9254de', icon: 'AlarmClock' }
])

async function exportDept() {
  const blob = await http.get('/reports/dept-stats/export', { responseType: 'blob' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '部门资产统计.xlsx'
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(async () => {
  const [ds, rc, gt, dt] = await Promise.all([
    http.get('/reports/dept-stats'),
    http.get('/reports/repair-cost'),
    http.get('/reports/growth-trend'),
    http.get('/reports/depreciation-trend')
  ])
  deptStats.value = ds.list.map((d) => ({
    dept: d.dept, ...Object.fromEntries(ds.statuses.map((s) => [s, d.by_status[s] || 0])),
    total: d.total, value: d.value
  })).map((r) => ({ dept: r.dept, 在库: r.in_stock, 在用: r.in_use, 维修中: r.repair, 已报废: r.scrapped, 合计: r.total, 资产总值: r.value }))
  repairStats.value = rc
  depTrend.value = dt
  loadIdle()

  echarts.init(repairChart.value).setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { top: 10, left: 130, right: 30, bottom: 24 },
    xAxis: { type: 'value' },
    yAxis: { type: 'category', data: rc.top_assets.map((a) => a.name).reverse(), axisLabel: { fontSize: 12, width: 110, overflow: 'truncate' } },
    series: [{ type: 'bar', data: rc.top_assets.map((a) => a.total_cost).reverse(), itemStyle: { color: '#e6a23c', borderRadius: 4 }, barMaxWidth: 16 }]
  })

  echarts.init(growthChart.value).setOption({
    tooltip: { trigger: 'axis' },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    grid: { top: 20, left: 44, right: 44, bottom: 40 },
    xAxis: { type: 'category', data: gt.map((x) => x.month) },
    yAxis: [{ type: 'value', minInterval: 1 }, { type: 'value' }],
    series: [
      { name: '入库数量', type: 'bar', data: gt.map((x) => x.count), itemStyle: { color: '#409eff', borderRadius: 4 }, barMaxWidth: 18 },
      { name: '入库金额', type: 'line', yAxisIndex: 1, smooth: true, data: gt.map((x) => x.value), itemStyle: { color: '#67c23a' } }
    ]
  })

  echarts.init(depChart.value).setOption({
    tooltip: { trigger: 'axis', valueFormatter: (v) => '￥' + v },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    grid: { top: 20, left: 70, right: 20, bottom: 40 },
    xAxis: { type: 'category', data: dt.map((x) => x.month) },
    yAxis: { type: 'value' },
    series: [
      { name: '原值', type: 'line', smooth: true, data: dt.map((x) => x.price), itemStyle: { color: '#409eff' } },
      { name: '累计折旧', type: 'line', smooth: true, data: dt.map((x) => x.accumulated), itemStyle: { color: '#e6a23c' } },
      { name: '净值', type: 'line', smooth: true, areaStyle: { opacity: 0.15 }, data: dt.map((x) => x.net_value), itemStyle: { color: '#67c23a' } }
    ]
  })
})
</script>

<style scoped>
.chart { height: 250px; }
.chart-title { margin: 0 0 10px; font-size: var(--ams-fs-lg); font-weight: 600; }
.sec-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.sec-head h3 { margin: 0; font-size: var(--ams-fs-lg); }
</style>
