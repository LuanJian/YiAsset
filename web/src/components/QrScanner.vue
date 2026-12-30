<template>
  <el-dialog v-model="visible" title="扫码" class="dlg-md" @closed="stop" destroy-on-close>
    <div class="scanner-wrap">
      <div id="ams-qr-reader" />
      <div v-if="error" class="scanner-error">
        <el-icon :size="28"><VideoCamera /></el-icon>
        <p>{{ error }}</p>
      </div>
    </div>
    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { watch, ref, nextTick } from 'vue'

const visible = defineModel({ type: Boolean, default: false })
const emit = defineEmits(['decoded'])
const error = ref('')
let scanner = null

async function start() {
  error.value = ''
  await nextTick()
  try {
    const { Html5Qrcode } = await import('html5-qrcode')
    scanner = new Html5Qrcode('ams-qr-reader')
    await scanner.start(
      { facingMode: 'environment' },
      { fps: 10, qrbox: { width: 240, height: 240 } },
      (text) => {
        // 识别成功即停并上抛
        stop()
        visible.value = false
        const clean = String(text).trim()
        if (clean) emit('decoded', clean)
      },
      () => { /* 每帧未识别的回调，忽略 */ }
    )
  } catch (e) {
    error.value = '无法打开摄像头：请检查浏览器权限；注意摄像头扫码需要在 HTTPS 或 localhost 环境下使用（内网 IP 访问时请改用扫码枪或手动输入）。'
  }
}

function stop() {
  if (scanner) {
    scanner.stop().then(() => scanner?.clear()).catch(() => {})
    scanner = null
  }
}

watch(visible, (v) => {
  if (v) start()
  else stop()
})
</script>

<style scoped>
.scanner-wrap { min-height: 260px; display: flex; align-items: center; justify-content: center; background: #000; border-radius: 8px; overflow: hidden; }
.scanner-wrap :deep(video) { width: 100%; border-radius: 8px; }
.scanner-error { color: #f56c6c; text-align: center; padding: 30px 20px; font-size: var(--ams-fs-md); line-height: 1.8; }
</style>
