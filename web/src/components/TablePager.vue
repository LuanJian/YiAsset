<template>
  <el-pagination
    v-model:current-page="page"
    v-model:page-size="size"
    :page-sizes="PAGER_SIZES"
    :total="total"
    :layout="isMobile ? PAGER_LAYOUT_MOBILE : PAGER_LAYOUT"
    style="margin-top: 14px; justify-content: flex-end"
    @size-change="onSize"
    @current-change="onPage"
  />
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { PAGER_DEFAULT_SIZE, PAGER_SIZES, PAGER_LAYOUT, PAGER_LAYOUT_MOBILE } from '../utils/pager'

const page = defineModel({ type: Number, required: true })
const size = defineModel('size', { type: Number, required: true, default: PAGER_DEFAULT_SIZE })
defineProps({ total: { type: Number, default: 0 } })
const emit = defineEmits(['change'])

/** 移动端断点（规范 §8.1）：≤768px 去掉 jumper 并居中 */
const isMobile = ref(false)
let mql = null
const onMql = (e) => { isMobile.value = e.matches }
onMounted(() => {
  mql = window.matchMedia('(max-width: 768px)')
  isMobile.value = mql.matches
  mql.addEventListener('change', onMql)
})
onBeforeUnmount(() => {
  if (mql) mql.removeEventListener('change', onMql)
})

/** 规范 §4.2：改行数后 page 重置为 1，避免停在不存在的页 */
function onSize() {
  if (page.value !== 1) page.value = 1
  emit('change')
}
function onPage() {
  emit('change')
}
</script>
