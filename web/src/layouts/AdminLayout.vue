<template>
  <el-container class="admin-layout">
    <el-aside width="140px" class="aside">
      <div class="logo">
        <el-icon :size="22"><Box /></el-icon>
        <span>YiAsset</span>
      </div>
      <el-menu :default-active="$route.path" router class="menu">
        <template v-for="item in menus" :key="item.path">
          <el-menu-item :index="item.path">
            <el-icon><component :is="item.icon" /></el-icon>
            <span>{{ item.title }}</span>
          </el-menu-item>
        </template>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <div class="title">{{ $route.meta?.title || '' }}</div>
        <div class="right">
          <MsgBell />
          <el-dropdown>
            <span class="user">
              <el-avatar :size="30" style="background: #409eff">{{ (auth.user?.real_name || '?')[0] }}</el-avatar>
              <span class="name">{{ auth.user?.real_name }}（{{ auth.user?.role_name }}）</span>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item @click="profileVisible = true">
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
    <ProfileDialog v-model="profileVisible" />
  </el-container>
</template>

<script setup>
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useMsgStore } from '../stores/msg'
import MsgBell from '../components/MsgBell.vue'
import ProfileDialog from '../components/ProfileDialog.vue'

const auth = useAuthStore()
const msg = useMsgStore()
const router = useRouter()
const profileVisible = ref(false)

const ADMIN_MENUS = [
  { path: '/admin/dashboard', title: '数据看板', perm: 'dashboard:view', icon: 'DataBoard' },
  { path: '/admin/assets', title: '资产台账', perm: 'asset:view', icon: 'Box' },
  { path: '/admin/borrows', title: '领用审批', perm: 'borrow:approve', icon: 'Stamp' },
  { path: '/admin/transfers', title: '资产调拨', perm: 'transfer:manage', icon: 'Sort' },
  { path: '/admin/repairs', title: '维修工单', perm: 'repair:manage', icon: 'Tools' },
  { path: '/admin/returns', title: '归还验收', perm: 'return:accept', icon: 'Back' },
  { path: '/admin/scraps', title: '报废管理', perm: 'scrap:manage', icon: 'Delete' },
  { path: '/admin/inventory', title: '资产盘点', perm: 'inventory:manage', icon: 'List' },
  { path: '/admin/reports', title: '报表中心', perm: 'dashboard:view', icon: 'TrendCharts' },
  { path: '/admin/purchases', title: '采购管理', perm: 'purchase:manage', icon: 'ShoppingCart' },
  { path: '/admin/consumables', title: '耗材管理', perm: 'consumable:manage', icon: 'Paperclip' }
]
const SYS_MENUS = [
  { path: '/system/dashboard', title: '数据看板', perm: 'dashboard:view', icon: 'DataBoard' },
  { path: '/admin/reports', title: '报表中心', perm: 'dashboard:view', icon: 'TrendCharts' },
  { path: '/admin/purchases', title: '采购管理', perm: 'purchase:manage', icon: 'ShoppingCart' },
  { path: '/system/categories', title: '资产分类', perm: 'category:manage', icon: 'FolderOpened' },
  { path: '/system/areas', title: '存放区域', perm: 'area:manage', icon: 'LocationInformation' },
  { path: '/system/settings', title: '系统设置', perms: ['setting:manage', 'dept:manage', 'user:manage', 'role:manage', 'notice:manage', 'log:view'], icon: 'Setting' }
]

const menus = computed(() => {
  const source = auth.roleCode === 'sys_admin' ? SYS_MENUS : ADMIN_MENUS
  return source.filter((m) => (m.perms ? m.perms.some((p) => auth.hasPerm(p)) : auth.hasPerm(m.perm)))
})

onMounted(() => msg.startPolling())
onUnmounted(() => msg.stopPolling())

function doLogout() {
  auth.logout()
  router.push('/login')
}
</script>

<style scoped>
.admin-layout { height: 100vh; }
.aside { background: #001529; display: flex; flex-direction: column; }
.logo { color: #fff; font-size: var(--ams-fs-logo); font-weight: 600; padding: 18px 8px; display: flex; align-items: center; justify-content: center; position: relative; }
.logo .el-icon { position: absolute; left: 11px; }
.menu { border-right: none; background: transparent; flex: 1; }
.menu :deep(.el-menu-item) { color: #b7c0cd; padding: 0 !important; justify-content: center; position: relative; }
.menu :deep(.el-menu-item .el-icon) { position: absolute; left: 13px; margin-right: 0; }
.menu :deep(.el-menu-item.is-active) { color: #fff; background: #409eff; }
.menu :deep(.el-menu-item:hover) { background: rgba(255, 255, 255, 0.08); }
.header { background: #fff; display: flex; align-items: center; justify-content: space-between; box-shadow: 0 1px 4px rgba(0, 21, 41, 0.08); }
.title { font-size: var(--ams-fs-lg); font-weight: 600; }
.right { display: flex; align-items: center; gap: 22px; }
.user { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.name { font-size: var(--ams-fs-sub); }
.main { padding: 16px; overflow: auto; }

@media (max-width: 768px) {
  .aside { width: 64px !important; }
  .logo { justify-content: center; padding: 16px 8px; }
  .logo .el-icon { position: static; }
  .logo span { display: none; }
  .menu :deep(.el-menu-item) { padding: 0 !important; justify-content: center; }
  .menu :deep(.el-menu-item .el-icon) { position: static; }
  .menu :deep(.el-menu-item span) { display: none; }
  .name { display: none; }
  .main { padding: 10px; }
}
</style>
