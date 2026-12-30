<template>
  <el-card shadow="never" class="module-card">
    <template #header>
      <div class="module-card__head">
        <b>{{ title }}</b>
        <span v-if="hint" class="module-card__hint">{{ hint }}</span>
        <div v-if="$slots.actions" class="module-card__actions">
          <slot name="actions" />
        </div>
      </div>
    </template>
    <slot />
  </el-card>
</template>

<script setup>
// 设置页各功能模块的统一外框（对标 YiDesk）：标题在卡片头部左侧，操作按钮靠右，说明文字在两者之间（窄屏自动换行）。
defineProps({ title: { type: String, required: true }, hint: { type: String, default: '' } })
</script>

<style scoped>
.module-card { margin-bottom: 14px; }
.module-card__head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.module-card__hint { color: #909399; font-size: var(--ams-fs-sm); flex: 1; min-width: 0; line-height: 1.6; }
.module-card__head > b { flex-shrink: 0; font-size: var(--ams-fs-lg); }
.module-card__actions { display: flex; gap: 8px; align-items: center; flex-shrink: 0; margin-left: auto; }
</style>
