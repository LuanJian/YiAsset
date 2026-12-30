<template>
  <div class="stat-cards">
    <div class="stat-card" v-for="s in items" :key="s.label">
      <div class="icon" :style="{ background: s.color }">
        <el-icon :size="22"><component :is="s.icon" /></el-icon>
      </div>
      <div>
        <div class="num">{{ s.value }}</div>
        <div class="label">{{ s.label }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
/**
 * 统计卡片行（规范 §9.3）：Dashboard / ReportCenter 共用。
 * items: [{ label, value, color, icon }]，icon 为全局注册的 Element Plus 图标名。
 */
defineProps({
  items: { type: Array, required: true }
})
</script>
