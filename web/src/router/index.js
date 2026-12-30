import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const routes = [
  { path: '/login', component: () => import('../views/Login.vue') },
  {
    path: '/portal',
    component: () => import('../layouts/PortalLayout.vue'),
    children: [
      { path: '', component: () => import('../views/portal/PortalHome.vue') },
      { path: 'assets', component: () => import('../views/portal/AssetQuery.vue') },
      { path: 'consumables', component: () => import('../views/portal/ConsumablePortal.vue') },
      { path: 'my', component: () => import('../views/portal/MyAssets.vue') },
      { path: 'apps', component: () => import('../views/portal/MyApplications.vue') },
      { path: 'notices', component: () => import('../views/portal/PortalNotices.vue') },
      { path: 'profile', component: () => import('../views/portal/Profile.vue') },
      { path: 'approvals', component: () => import('../views/portal/MyApprovals.vue') }
    ]
  },
  {
    path: '/admin',
    component: () => import('../layouts/AdminLayout.vue'),
    children: [
      { path: 'dashboard', component: () => import('../views/admin/Dashboard.vue'), meta: { perm: 'dashboard:view', title: '数据看板' } },
      { path: 'assets', component: () => import('../views/admin/AssetList.vue'), meta: { perm: 'asset:view', title: '资产台账' } },
      { path: 'borrows', component: () => import('../views/admin/BorrowManage.vue'), meta: { perm: 'borrow:approve', title: '领用审批' } },
      { path: 'transfers', component: () => import('../views/admin/TransferManage.vue'), meta: { perm: 'transfer:manage', title: '资产调拨' } },
      { path: 'repairs', component: () => import('../views/admin/RepairManage.vue'), meta: { perm: 'repair:manage', title: '维修工单' } },
      { path: 'returns', component: () => import('../views/admin/ReturnManage.vue'), meta: { perm: 'return:accept', title: '归还验收' } },
      { path: 'scraps', component: () => import('../views/admin/ScrapManage.vue'), meta: { perm: 'scrap:manage', title: '报废管理' } },
      { path: 'inventory', component: () => import('../views/admin/InventoryManage.vue'), meta: { perm: 'inventory:manage', title: '资产盘点' } },
      { path: 'reports', component: () => import('../views/admin/ReportCenter.vue'), meta: { perm: 'dashboard:view', title: '报表中心' } },
      { path: 'purchases', component: () => import('../views/admin/PurchaseManage.vue'), meta: { perm: 'purchase:manage', title: '采购管理' } },
      { path: 'consumables', component: () => import('../views/admin/ConsumableManage.vue'), meta: { perm: 'consumable:manage', title: '耗材管理' } }
    ]
  },
  {
    path: '/system',
    component: () => import('../layouts/AdminLayout.vue'),
    children: [
      { path: 'dashboard', component: () => import('../views/admin/Dashboard.vue'), meta: { perm: 'dashboard:view', title: '数据看板' } },
      { path: 'depts', redirect: { path: '/system/settings', query: { tab: 'depts' } } },
      { path: 'users', redirect: { path: '/system/settings', query: { tab: 'users' } } },
      { path: 'roles', redirect: { path: '/system/settings', query: { tab: 'roles' } } },
      { path: 'categories', component: () => import('../views/system/CategoryManage.vue'), meta: { perm: 'category:manage', title: '资产分类' } },
      { path: 'areas', component: () => import('../views/system/AreaManage.vue'), meta: { perm: 'area:manage', title: '存放区域' } },
      { path: 'notices', redirect: { path: '/system/settings', query: { tab: 'notices' } } },
      { path: 'logs', redirect: { path: '/system/settings', query: { tab: 'logs' } } },
      { path: 'settings', component: () => import('../views/system/Settings.vue'), meta: { perms: ['setting:manage', 'dept:manage', 'user:manage', 'role:manage', 'notice:manage', 'log:view'], title: '系统设置' } }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/login' }
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.path === '/login') return auth.isLogin ? auth.homePath : true
  if (!auth.isLogin) return '/login'
  const needPerms = to.meta?.perms || (to.meta?.perm ? [to.meta.perm] : [])
  if (needPerms.length && !needPerms.some((p) => auth.hasPerm(p))) return auth.homePath
  if ((to.path.startsWith('/admin') || to.path.startsWith('/system')) && auth.roleCode === 'employee') return '/portal'
  return true
})

export default router
