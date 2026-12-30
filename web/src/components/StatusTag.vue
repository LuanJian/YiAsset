<template>
  <el-tag :size="size" :type="tagType" effect="plain">{{ text }}</el-tag>
</template>

<script setup>
import { computed } from 'vue'

/**
 * 状态标签（规范 §6.1 / §9.3）：状态映射集中在 utils/status.js，
 * 页面禁止内联三元颜色映射。传两个映射表：
 *   <StatusTag :value="row.status" :text-map="ASSET_STATUS" :tag-map="ASSET_STATUS_TAG" />
 * 布尔场景（启用/停用）直接传 :value="!!row.status"。
 * 未命中时兜底「未知/info」，不抛错。
 */
const props = defineProps({
  value: { type: [String, Number, Boolean], default: null },
  textMap: { type: Object, required: true },
  tagMap: { type: Object, required: true },
  size: { type: String, default: 'default' },
  fallbackText: { type: String, default: '未知' }
})

const text = computed(() => props.textMap[props.value] ?? props.fallbackText)
const tagType = computed(() => props.tagMap[props.value] ?? 'info')
</script>
