<template>
  <el-tabs v-model="activeTab" class="settings">
    <el-tab-pane v-if="auth.hasPerm('setting:manage')" label="基础设置" name="general">
      <ModuleCard title="审批流程" hint="开启后，员工提交的领用/转移申请先由部门「审批负责人」审批，通过后再转资产管理员审批；负责人未设置或为本人时自动跳过部门级">
        <el-form label-width="120px" class="setting-form">
          <el-form-item label="多级审批">
            <el-switch v-model="approvalOn" active-text="开启（部门负责人先审）" inactive-text="关闭（资产管理员直审）" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" @click="saveApproval">保存</el-button>
          </el-form-item>
        </el-form>
      </ModuleCard>

      <ModuleCard title="IM 消息推送" hint="待办通知推送到企业微信群 / 钉钉群 / 飞书群机器人，仅支持公网地址">
        <el-form label-width="120px" class="setting-form">
          <el-form-item label="推送平台">
            <el-radio-group v-model="form.im_type">
              <el-radio value="off">关闭</el-radio>
              <el-radio value="wecom">企业微信</el-radio>
              <el-radio value="dingtalk">钉钉</el-radio>
              <el-radio value="feishu">飞书</el-radio>
            </el-radio-group>
          </el-form-item>
          <template v-if="form.im_type !== 'off'">
            <el-form-item label="Webhook 地址">
              <el-input v-model="form.im_webhook_url" placeholder="群机器人 Webhook 完整地址（https://…）" />
            </el-form-item>
            <el-form-item v-if="form.im_type === 'dingtalk'" label="加签密钥">
              <el-input v-model="form.im_webhook_secret" placeholder="已配置则留空不修改（钉钉加签时填写）" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" plain :loading="imTesting" @click="testIM">发送测试消息</el-button>
              <span v-if="imResult" class="tips" :style="{ color: imResult.ok ? '#67c23a' : '#f56c6c' }">{{ imResult.detail }}</span>
            </el-form-item>
            <el-form-item>
              <div class="tips">获取：{{ webhookHelp }} → 添加群机器人 → 复制 Webhook 地址。</div>
            </el-form-item>
          </template>
        </el-form>
      </ModuleCard>

      <ModuleCard title="邮件通知" hint="新待办（领用/转移/维修/归还/报废/采购申请）会邮件通知对应管理员，用户资料中需填写邮箱">
        <el-form label-width="120px" class="setting-form">
          <el-form-item label="邮件通知">
            <el-switch v-model="mailOn" active-text="开启" inactive-text="关闭" />
          </el-form-item>
          <template v-if="mailOn">
            <el-form-item label="SMTP 服务器">
              <div class="inline-row">
                <el-input v-model="form.smtp_host" placeholder="如 smtp.company.com（支持内网）" />
                <el-input v-model="form.smtp_port" placeholder="端口" style="width: 100px" />
              </div>
            </el-form-item>
            <el-form-item label="账号">
              <div class="inline-row">
                <el-input v-model="form.smtp_user" placeholder="发件账号" />
                <el-input v-model="form.smtp_pass" type="password" show-password placeholder="密码/授权码，已配置则留空不修改" />
              </div>
            </el-form-item>
            <el-form-item label="发件人显示">
              <el-input v-model="form.smtp_from" placeholder="资产管理系统 <ams@company.com>" />
            </el-form-item>
            <el-form-item label="测试收件人">
              <div class="inline-row">
                <el-input v-model="mailTestTo" placeholder="接收测试邮件的邮箱" />
                <el-button plain :loading="mailTesting" @click="testMail">发送测试</el-button>
              </div>
            </el-form-item>
            <el-form-item v-if="mailResult">
              <span class="tips" :style="{ color: mailResult.ok ? '#67c23a' : '#f56c6c' }">{{ mailResult.detail }}</span>
            </el-form-item>
          </template>
          <el-form-item>
            <el-button type="primary" @click="saveAll">保存全部通知设置</el-button>
          </el-form-item>
        </el-form>
      </ModuleCard>

      <ModuleCard title="YiDesk 对接" hint="报修提交后自动在 YiDesk 建单（同一维修单号幂等，不重复建单）；YiDesk 不可用时自动进入重试队列（60 秒×5 次），本地维修流程不受影响">
        <el-form label-width="120px" class="setting-form">
          <el-form-item label="报修推送">
            <el-switch v-model="pushOn" active-text="推送 YiDesk 建单" inactive-text="不推送" />
          </el-form-item>
          <template v-if="pushOn">
            <el-form-item label="YiDesk 地址">
              <el-input v-model="form.yidesk_base_url" placeholder="如 http://192.168.x.x:8000（内网地址允许）" />
            </el-form-item>
            <el-form-item label="YiDesk API Key">
              <el-input v-model="form.yidesk_api_key" type="password" show-password placeholder="在 YiDesk 开放平台创建；已配置则留空不修改" />
            </el-form-item>
          </template>
          <el-form-item>
            <el-button type="primary" @click="saveYidesk">保存对接设置</el-button>
          </el-form-item>
        </el-form>
      </ModuleCard>

      <ModuleCard title="API Key" hint="供 YiDesk 等内网系统只读查询资产财务信息（GET /api/open/assets/{资产编号}，请求头 X-API-Key）；明文仅在创建时显示一次，请立即保存">
        <el-form label-width="120px" class="setting-form">
          <el-form-item label="新 Key 名称">
            <div class="inline-row">
              <el-input v-model="newKeyName" placeholder="如：yidesk-prod" />
              <el-button type="primary" plain @click="createKey">创建</el-button>
            </div>
          </el-form-item>
        </el-form>
        <el-alert v-if="newKeyPlain" type="warning" :closable="false" style="margin-bottom: 10px">
          <template #title>
            请立即复制（仅显示一次）：<code style="word-break: break-all">{{ newKeyPlain }}</code>
            <el-button size="small" type="primary" plain style="margin-left: 8px" @click="copyKey">复制</el-button>
          </template>
        </el-alert>
        <el-table :data="apiKeys" size="small" max-height="200">
          <template #empty>
            <el-empty description="还没有 API Key，在上方填写名称后点击「创建」" :image-size="80" />
          </template>
          <el-table-column prop="name" label="名称" min-width="115" show-overflow-tooltip>
            <template #default="{ row }">{{ row.name }}<span v-if="row.key_hint" class="muted">（{{ row.key_hint }}）</span></template>
          </el-table-column>
          <el-table-column prop="scopes" label="作用域" width="88" show-overflow-tooltip />
          <el-table-column label="状态" width="62">
            <template #default="{ row }">
              <StatusTag size="small" :value="!!row.enabled" :text-map="ENABLE_STATUS" :tag-map="ENABLE_STATUS_TAG" />
            </template>
          </el-table-column>
          <el-table-column prop="last_used_at" label="最近使用" width="160">
            <template #default="{ row }">{{ row.last_used_at || '-' }}</template>
          </el-table-column>
          <el-table-column label="操作" width="120">
            <template #default="{ row }">
              <div class="row-actions">
                <el-button size="small" @click="toggleKey(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>
                <el-button size="small" type="danger" plain @click="delKey(row)">删除</el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </ModuleCard>

      <ModuleCard title="数据备份" hint="系统每日自动备份数据库至 backend/data/backups/（保留最近 14 份），也可手动生成并下载一份当前备份；恢复方法：停止服务 → 用备份文件替换 backend/data/ams.db → 重启服务">
        <template #actions>
          <el-button type="primary" plain :loading="backing" @click="backupNow"><el-icon><Download /></el-icon>备份并下载</el-button>
          <el-button @click="loadBackups"><el-icon><Refresh /></el-icon>刷新列表</el-button>
        </template>
        <el-table :data="backups" size="small" max-height="220">
          <template #empty>
            <el-empty description="还没有备份文件，点击右上角「备份并下载」立即生成" :image-size="80" />
          </template>
          <el-table-column prop="name" label="备份文件" min-width="200" />
          <el-table-column label="大小" width="80">
            <template #default="{ row }">{{ (row.size / 1024).toFixed(0) }} KB</template>
          </el-table-column>
          <el-table-column prop="created_at" label="时间" width="165" />
        </el-table>
      </ModuleCard>
    </el-tab-pane>

    <el-tab-pane v-if="auth.hasPerm('dept:manage')" label="组织架构" name="depts" lazy>
      <DeptManage embedded />
    </el-tab-pane>
    <el-tab-pane v-if="auth.hasPerm('user:manage')" label="用户管理" name="users" lazy>
      <UserManage embedded />
    </el-tab-pane>
    <el-tab-pane v-if="auth.hasPerm('role:manage')" label="角色权限" name="roles" lazy>
      <RoleManage embedded />
    </el-tab-pane>
    <el-tab-pane v-if="auth.hasPerm('notice:manage')" label="通知公告" name="notices" lazy>
      <NoticeManage embedded />
    </el-tab-pane>
    <el-tab-pane v-if="auth.hasPerm('log:view')" label="操作日志" name="logs" lazy>
      <LogList embedded />
    </el-tab-pane>
  </el-tabs>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api'
import { useAuthStore } from '../../stores/auth'
import StatusTag from '../../components/StatusTag.vue'
import ModuleCard from '../../components/ModuleCard.vue'
import { ENABLE_STATUS, ENABLE_STATUS_TAG } from '../../utils/status'
import DeptManage from './DeptManage.vue'
import UserManage from './UserManage.vue'
import RoleManage from './RoleManage.vue'
import NoticeManage from './NoticeManage.vue'
import LogList from './LogList.vue'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const TABS = [
  { name: 'general', perm: 'setting:manage' },
  { name: 'depts', perm: 'dept:manage' },
  { name: 'users', perm: 'user:manage' },
  { name: 'roles', perm: 'role:manage' },
  { name: 'notices', perm: 'notice:manage' },
  { name: 'logs', perm: 'log:view' }
]
const allowedTabs = computed(() => TABS.filter((t) => auth.hasPerm(t.perm)).map((t) => t.name))
const activeTab = ref('')
function syncTabFromRoute() {
  const q = String(route.query.tab || '')
  activeTab.value = allowedTabs.value.includes(q) ? q : (allowedTabs.value[0] || '')
}
watch(() => route.query.tab, syncTabFromRoute)
watch(activeTab, (name) => {
  if (name && route.query.tab !== name) router.replace({ query: { ...route.query, tab: name } })
})

const form = reactive({
  im_type: 'off', im_webhook_url: '', im_webhook_secret: '',
  approval_multi_level: 'off',
  mail_enabled: 'off', smtp_host: '', smtp_port: '465', smtp_user: '', smtp_pass: '', smtp_from: '',
  ams_push_to_yidesk: 'off', yidesk_base_url: '', yidesk_api_key: ''
})
const approvalOn = ref(false)
const mailOn = ref(false)
const pushOn = ref(false)
const newKeyName = ref('')
const newKeyPlain = ref('')
const apiKeys = ref([])
const imTesting = ref(false)
const imResult = ref(null)
const mailTesting = ref(false)
const mailResult = ref(null)
const mailTestTo = ref('')
const backups = ref([])
const backing = ref(false)

const webhookHelp = computed(() => ({
  wecom: '企业微信群 → 右键群设置 → 群机器人',
  dingtalk: '钉钉群 → 群设置 → 智能群助手',
  feishu: '飞书群 → 设置 → 群机器人'
}[form.im_type] || ''))

const SECRET_FIELDS = ['im_webhook_secret', 'smtp_pass', 'yidesk_api_key']
const SECRET_MASK = '******'

async function load() {
  const cfg = await http.get('/sys/settings')
  // 后端只返回掩码：清空输入框，留空保存即保持原值不变
  for (const k of SECRET_FIELDS) if (cfg[k] === SECRET_MASK) cfg[k] = ''
  Object.assign(form, cfg)
  approvalOn.value = cfg.approval_multi_level === 'on'
  mailOn.value = cfg.mail_enabled === 'on'
  pushOn.value = cfg.ams_push_to_yidesk === 'on'
  loadBackups()
  loadKeys()
}
async function saveYidesk() {
  await http.put('/sys/settings', { ams_push_to_yidesk: pushOn.value ? 'on' : 'off', yidesk_base_url: form.yidesk_base_url, yidesk_api_key: form.yidesk_api_key })
  ElMessage.success('YiDesk 对接设置已保存')
}
async function loadKeys() {
  try { apiKeys.value = await http.get('/sys/api-keys') } catch { /* 忽略 */ }
}
async function createKey() {
  if (!newKeyName.value) return ElMessage.warning('请填写 Key 名称')
  const r = await http.post('/sys/api-keys', { name: newKeyName.value, scopes: 'asset:read' })
  newKeyPlain.value = r.key
  newKeyName.value = ''
  ElMessage.success('Key 已创建，请立即复制保存')
  loadKeys()
}
async function copyKey() {
  try { await navigator.clipboard.writeText(newKeyPlain.value); ElMessage.success('已复制') } catch { ElMessage.warning('复制失败，请手动选择复制') }
}
async function toggleKey(row) {
  await http.put(`/sys/api-keys/${row.id}/toggle`)
  loadKeys()
}
async function delKey(row) {
  await ElMessageBox.confirm(`删除 API Key「${row.name}」？使用该 Key 的系统将立即失去访问权限。`, '提示', { type: 'warning' })
  await http.delete(`/sys/api-keys/${row.id}`)
  ElMessage.success('已删除')
  loadKeys()
}
async function saveApproval() {
  await http.put('/sys/settings', { approval_multi_level: approvalOn.value ? 'on' : 'off' })
  ElMessage.success('审批流程设置已保存')
}
async function saveAll() {
  await http.put('/sys/settings', { ...form, mail_enabled: mailOn.value ? 'on' : 'off' })
  ElMessage.success('通知设置已保存')
}
async function testIM() {
  imTesting.value = true
  imResult.value = null
  try { imResult.value = await http.post('/sys/settings/im-test', form) } catch { /* 已提示 */ } finally { imTesting.value = false }
}
async function testMail() {
  mailTesting.value = true
  mailResult.value = null
  try { mailResult.value = await http.post('/sys/settings/mail-test', { to: mailTestTo.value }) } catch (e) { mailResult.value = { ok: false, detail: '发送失败' } } finally { mailTesting.value = false }
}
async function loadBackups() {
  try { backups.value = await http.get('/sys/backup/list') } catch { /* 忽略 */ }
}
async function backupNow() {
  backing.value = true
  try {
    const blob = await http.get('/sys/backup/download', { responseType: 'blob' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `ams-backup-${new Date().toISOString().slice(0, 10)}.db`
    a.click()
    URL.revokeObjectURL(url)
    ElMessage.success('备份已生成并下载')
    loadBackups()
  } finally { backing.value = false }
}
onMounted(() => {
  syncTabFromRoute()
  if (auth.hasPerm('setting:manage')) load()
})
</script>

<style scoped>
.settings { background: #fff; padding: 14px 18px; border-radius: 8px; }
.setting-form { max-width: 760px; }
.inline-row { display: flex; gap: 8px; width: 100%; }
.tips { font-size: var(--ams-fs-sm); color: #909399; line-height: 1.7; }
.tips code { background: #f5f7fa; padding: 1px 5px; border-radius: 3px; }
@media (max-width: 768px) {
  .settings { padding: 10px; }
  .inline-row { flex-wrap: wrap; }
  .inline-row > * { flex: 1 1 140px; }
}
</style>
