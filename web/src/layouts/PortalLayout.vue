<template>
  <el-container class="portal-layout">
    <el-header class="header">
      <div class="logo">
        <el-icon :size="22" color="#409eff"><Box /></el-icon>
        <span>YiAsset 员工门户</span>
      </div>
      <el-menu mode="horizontal" :default-active="$route.path" router class="nav" :ellipsis="false">
        <el-menu-item index="/portal"><el-icon><HomeFilled /></el-icon>首页</el-menu-item>
        <el-menu-item index="/portal/assets"><el-icon><Search /></el-icon>资产查询</el-menu-item>
        <el-menu-item index="/portal/consumables"><el-icon><Paperclip /></el-icon>耗材领用</el-menu-item>
        <el-menu-item index="/portal/my"><el-icon><Suitcase /></el-icon>我的资产</el-menu-item>
        <el-menu-item index="/portal/apps"><el-icon><Tickets /></el-icon>申请记录</el-menu-item>
        <el-menu-item index="/portal/notices"><el-icon><Bell /></el-icon>通知公告</el-menu-item>
        <el-menu-item v-if="isDeptLeader" index="/portal/approvals">
          <el-icon><Stamp /></el-icon>我的审批
          <el-badge v-if="approvalCount" :value="approvalCount" style="margin-left: 4px" />
        </el-menu-item>
      </el-menu>
      <div class="right">
        <MsgBell />
        <el-dropdown>
          <span class="user">
            <el-avatar :size="30" style="background: #409eff">{{ (auth.user?.real_name || '?')[0] }}</el-avatar>
            <span class="name">{{ auth.user?.real_name }}</span>
            <el-icon><ArrowDown /></el-icon>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item @click="$router.push('/portal/profile')">
                <el-icon><User /></el-icon> 个人中心
              </el-dropdown-item>
              <el-dropdown-item divided @click="doLogout">
                <el-icon><SwitchButton /></el-icon> 退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </el-header>
    <el-main class="main">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import http from '../api'
import { useAuthStore } from '../stores/auth'
import { useMsgStore } from '../stores/msg'
import MsgBell from '../components/MsgBell.vue'

const auth = useAuthStore()
const msg = useMsgStore()
const router = useRouter()
const approvalCount = ref(0)

/** 是否某部门负责人（显示"我的审批"菜单） */
const isDeptLeader = computed(() => true) // 由接口结果决定：无待办且非负责人时列表为空，菜单保留但无角标

onMounted(async () => {
  msg.startPolling()
  try {
    const list = await http.get('/portal/my-approvals')
    approvalCount.value = list.length
  } catch { /* 员工无部门级待办 */ }
})
onUnmounted(() => msg.stopPolling())

function doLogout() {
  auth.logout()
  router.push('/login')
}
</script>

<style scoped>
.portal-layout { height: 100vh; }
.header { background: #fff; display: flex; align-items: center; gap: 24px; box-shadow: 0 1px 4px rgba(0, 21, 41, 0.08); padding: 0 24px; }
.logo { display: flex; align-items: center; gap: 8px; font-size: var(--ams-fs-logo); font-weight: 600; white-space: nowrap; }
.nav { flex: 1; border-bottom: none; }
.right { display: flex; align-items: center; gap: 20px; }
.user { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.name { font-size: var(--ams-fs-sub); }
.main { padding: 20px 24px; overflow: auto; background: #f5f7fa; }

@media (max-width: 768px) {
  .header { gap: 10px; padding: 0 12px; }
  .logo span { display: none; }
  .nav :deep(.el-menu-item) { padding: 0 12px; }
  .name { display: none; }
  .main { padding: 12px; }
}
</style>
