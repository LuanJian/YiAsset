import { reactive } from 'vue'

// 全局响应式断点：表格列用 v-if="!bp.mobile / !bp.narrow" 控制显隐。
// 不要用 CSS display:none 隐藏 el-table-column 的单元格 —— 会导致 colgroup 与单元格错位。
export const bp = reactive({ mobile: false, narrow: false })

if (typeof window !== 'undefined') {
  const mqMobile = window.matchMedia('(max-width: 768px)')
  const mqNarrow = window.matchMedia('(max-width: 1480px)')
  const sync = () => {
    bp.mobile = mqMobile.matches
    bp.narrow = mqNarrow.matches
  }
  sync()
  mqMobile.addEventListener('change', sync)
  mqNarrow.addEventListener('change', sync)
}
