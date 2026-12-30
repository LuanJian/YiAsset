# CHANGELOG（开发变更历史）

> 本文件记录 YiAsset 的开发历程（内部迭代批次存档）；面向使用者的功能与部署说明见 [README.md](README.md)。
> 当前状态：v1.0 核心版 + 增强批次 + YiAsset × YiDesk 打通已落地（2026-12）；后端已迁移为 Python FastAPI + SQLAlchemy（SQLite / MySQL）。

## 目录

- [开发路线图](#开发路线图)
- [待开发计划](#待开发计划)
- [迭代批次存档](#迭代批次存档)
- [附录：验证记录](#附录验证记录)

---

## 开发路线图

### v1.0 核心版（✅ 已完成 2026-11）

- [x] 三角色（系统管理员 / 资产管理员 / 企业员工）与 26 个权限点、前后端分离架构
- [x] 资产台账（增删改查 / Excel 导入导出 / 二维码标签 / 全生命周期流转时间线）
- [x] 领用申请与审批发放、资产调拨与转移、维修工单、归还验收
- [x] 资产盘点（快照建任务 / 扫码 / 差异处理 / 导出）
- [x] 数据看板、站内消息、通知公告、操作日志、系统管理（组织 / 用户 / 角色 / 分类 / 区域）
- [x] 安全增强：bcrypt 哈希、JWT 12h、登录失败锁定、参数绑定、审计日志

### 增强批次（✅ 已完成 2026-12）

- [x] **A1 折旧管理**：年限平均法折旧（净值 / 累计折旧 / 月折旧）
- [x] **A2 报废审批流**：资产管理员提交 → 系统管理员审批，处置方式与处置收入登记
- [x] **A3 采购入库流程**：采购申请 → 审批 → 到货验收入库批量建档
- [x] **B2 盘点差异闭环**：差异单（找回 / 转报废 / 关闭）
- [x] **B3 离职异动盘点**：禁用员工账号自动建专项盘点任务
- [x] **B4 调拨签收与撤销**：调拨给使用人需接收人签收确认
- [x] **C2 资产附件**：照片 / 发票 / 文档上传预览
- [x] **C3 闲置资产识别**：在库超阈值清单
- [x] **D1 报表中心**：部门统计 / 增长趋势 / 折旧趋势 / 维修费用 TOP10

### 第四/五批：体验完善 + 流程权限深化（✅ 已完成 2026-12）

- [x] 手机摄像头扫码（html5-qrcode）
- [x] 保修期管理（到期前 30 天提醒、报表清单）
- [x] 用户批量导入（Excel 模板、逐行错误报告）
- [x] 数据备份（每日自动 + 手动下载 + 备份列表）
- [x] 操作日志（登录成功 / 失败 / 写操作筛选与导出）
- [x] 盘点拍照留痕
- [x] 多级审批流（可配置开关 + 部门审批负责人）
- [x] 部门资产管理员（分管部门过滤）
- [x] 归还到期预提醒（到期前 3 天）
- [x] 邮件通知（SMTP）
- [x] IM 消息推送（企业微信 / 钉钉 / 飞书）
- [x] 耗材管理（台账 / 出入库 / 员工自助领用）

### YiAsset × YiDesk 打通（✅ 已完成 2026-12-27）

- [x] P0-1 资产编号编码改造（`前缀-序号` + 一次性迁移脚本）
- [x] P0-2 服务间 API Key
- [x] P0-3 开放只读接口 `GET /api/open/assets/{asset_no}`
- [x] P1-1 维修单推送 YiDesk（outbox 重试，不阻塞本地流程）
- [x] P1-2 维修列表展示 YiDesk 工单链接
- [ ] P2-1 SSO（方案 A）— 规划中
- [ ] P2-2 反向回调 — 规划中

### 前端设计规范落地（✅ 已完成 2026-12-27；批次三 2026-12-28 补齐）

- [x] 批次一（P0）：`styles/tokens.css`、`.row-actions` 与三档弹窗宽度类、`utils/pager.js`
- [x] 批次二（P1）：弹窗宽度三档收敛、操作列 `.row-actions`、分页接 pager 常量
- [x] 批次三（P2）：`StatusTag` / `TablePager` / `StatCards` 组件抽取；21 个列表页空状态文案；`.col-sm-hide` 移动端隐藏列；列宽收敛（1440 视口无横向滚动）

### 文档体系完善（✅ 2026-12-28）

- [x] README 按 YiDesk 文档格式重写（命名含义 / 系统亮点 / 功能总览 / 界面预览 / 架构 / 权限矩阵 / API 概览 / 常见问题 / 文档索引）
- [x] 新增 `docs/DEPLOY.md`、`docs/CONFIG.md`、`docs/DEV.md`、`CHANGELOG.md`
- [x] 新增 `docs/screenshots/` 22 张界面实拍（1440×810）
- [x] 修正 README 与代码不一致的数字（16 组路由 / 134 端点 / 27 张表 / 200 项测试）

### 系统设置排版对标 YiDesk（✅ 已完成 2026-12-30）

- [x] 系统设置根布局改为 YiDesk 风格 `el-tabs.settings`（白底卡片 14px 18px 内边距），移除双层嵌套 page-card
- [x] 新增 `components/ModuleCard.vue`（标题 + 说明 + 右侧操作按钮统一外框）；基础设置拆分为 审批流程 / IM 消息推送 / 邮件通知 / YiDesk 对接 / API Key / 数据备份 6 个模块卡片，单列堆叠、表单最大宽 760px，不再左右两栏高低错乱
- [x] 组织架构 / 用户管理 / 角色权限 / 通知公告 / 操作日志 5 个页签统一为「工具栏 + `el-card shadow="never"` 表格 + 分页」，与 YiDesk 设置页表格结构一致
- [x] 数据备份操作按钮移入卡片头部右侧，API Key 与备份表随卡片铺满宽度；1440 下各页签表格无换行、无横向滚动

### 系统设置页签整合（✅ 已完成 2026-12-30）

- [x] 将「组织架构 / 用户管理 / 角色权限 / 通知公告 / 操作日志」合并进「系统设置」，以标签页形式切换（基础设置 / 组织架构 / 用户管理 / 角色权限 / 通知公告 / 操作日志），左侧菜单移除这 5 项
- [x] 标签页按权限点分别控制显隐（dept:manage / user:manage / role:manage / notice:manage / log:view / setting:manage），无 setting:manage 但有其他任一权限的账号也可进入并按首个可用页签展示
- [x] 旧路由 `/system/depts|users|roles|notices|logs` 重定向到 `/system/settings?tab=...`，保持旧链接可用；切换页签同步 URL query
- [x] 路由守卫支持 `meta.perms` 任一权限命中；5 个原页面组件支持 `embedded` 模式（嵌入时不重复渲染 page-card）

### 管理端侧边栏与品牌文案调整（✅ 已完成 2026-12-30）

- [x] 左侧 Logo 由「YiAsset 管理端」改为「YiAsset」，系统管理员 / 资产管理员及其他拥有后台权限的账号均不再显示「管理端」字样
- [x] 左侧边栏宽度 210px → 140px；Logo 与菜单项文字水平居中，左侧边框到文字距离 = 文字到右侧边框距离（Logo 41px / 菜单 42px），图标绝对定位在左侧（Logo 11px / 菜单 13px），菜单文字无裁切

### 表格列宽修复（✅ 已完成 2026-12-29）

- [x] 全部后台/系统/门户表格重算列宽：日期时间 165px、单号 125–140px、姓名 80–90px、状态 78–92px、金额 80–95px；操作列按 `.row-actions` 按钮实宽 + 内边距给足（修复维修/报废/资产等列按钮被裁切）
- [x] 长文本列统一改为 `min-width` + `show-overflow-tooltip`（名称/标题/说明/原因/路径），只让主文本列吸收剩余宽度，消除「大量空白列」与主列被挤换行
- [x] 新增 `composables/useBreakpoint.js`（`bp.mobile` ≤768px / `bp.narrow` ≤1480px）；窄桌面用 `v-if` 隐藏次要列（部门、净值、审批意见、申请原因、原因、采购理由），修复 1440 视口横向滚动
- [x] 修复原 `.col-sm-hide { display:none }` 隐藏 `el-table-column` 单元格导致 `colgroup` 错位的隐患，改为 `v-if` 列显隐
- [x] 盘点执行抽屉宽度 760px → 980px，明细/差异两张表列宽收紧，消除抽屉内表格横向溢出
- [x] 设置页 API Key 表合并「名称 + 标识」列并移除独立标识列，适配半宽卡片；修正备份目录提示文案为 `backend/data/backups/`
- [x] 设计规范 `docs/AMS-FRONTEND-DESIGN.md` 新增 §3.3 列宽规范，更新 §8 响应式断点与 §11 验收口径

### 字号体系对标 YiDesk（✅ 已完成 2026-12-29）

- [x] `tokens.css` 字号 Token 扩展为 8 档：11 / 12 / 13 / 14 / 15 / 16 / 22 / 24px（对齐 YiDesk：14px 正文、12px 说明、15px 标题、24px 统计值）
- [x] `styles.css` 统一全局字号：`body` 14px、`h3` 15px/600、`h4` 14px/600、表格 14px、alert 标题 13px / 描述 12px；统计卡数字 24px、标签 12px
- [x] 全站组件替换硬编码字号为 `var(--ams-fs-*)`：登录页、后台/门户布局、看板、报表、台账、系统设置、消息、扫码、员工端各页；修复裸 `h3/h4` 默认字号（约 18.7px/16px）造成的标题大小不一
- [x] 移动端：统计卡数字 22px、表格 12px；输入类控件字号提升至 16px（防 iOS 聚焦放大，与 YiDesk 一致）
- [x] 设计规范 `docs/AMS-FRONTEND-DESIGN.md` 新增 §1.4 字号体系

### 安全加固与代码清理（✅ 已完成 2026-12-29）

- [x] 上传文件校验改为「扩展名白名单 + 文件头魔数」，阻断伪装图片/HTML 的同源存储型 XSS；全局响应加 `X-Content-Type-Options: nosniff`
- [x] 审计日志脱敏补齐 `smtp_pass` / `im_webhook_secret` / `yidesk_api_key`；系统设置读取敏感项改为掩码回显，留空保存保持原值
- [x] Webhook SSRF 校验改为 DNS 解析后逐 IP 判定（拦截十进制/十六进制/IPv6 映射等绕过）
- [x] 部门数据权限（`managed_depts`）补齐：调拨撤销/驳回、维修完成/转报废/重试、归还验收、报废申请/驳回、采购验收、盘点完成/取消/删除/导出/拍照/盘盈；驳回转移不可越过部门审批
- [x] 资产详情/下拉选项改为 `asset:view` + 分管范围；员工端资产列表不再返回采购价
- [x] 令牌支持登出吊销（jti 黑名单）与改密/重置后失效（`sys_user.token_epoch`）；登录失败提示统一，密码上限 72 字节
- [x] SMTP 不再降级明文登录；Excel 导出防公式注入、导入防 zip 炸弹；CORS 默认仅同源、`/docs` 默认关闭、SPA 路径判断改用 `is_relative_to`
- [x] 业务健壮性：耗材库存改为条件原子扣减、采购入库数量上限与撤回人校验、部门/分类父子环校验、删除资产/盘点任务级联清理附件与差异、唯一约束冲突返回 400
- [x] 清理死代码与残留：删除未用的 `reset_config` / `models.database.get_db` / `ASSET_NO_RE` / 未用导入与死分支，状态映射统一到 `services/status.py`，移除前端未用依赖 `dayjs`，补充 pytest 单元测试

### 后端技术栈统一为 Python（✅ 已完成 2026-12-28）

- [x] 后端由 Node.js Express + `node:sqlite` 迁移为 **Python FastAPI + SQLAlchemy 2.x**（与 YiDesk 一致）
- [x] 数据库支持 SQLite（默认）/ MySQL（`database_url` + pymysql），SQL 保持方言无关
- [x] 配置方式对齐 YiDesk：仓库根 `config.yaml` + `AMS_*` 环境变量覆盖；`jwt_secret` 为示例值或过弱时拒绝启动
- [x] APScheduler 定时任务（逾期提醒 6h / 自动备份 24h / outbox 重试 60s）、PyJWT + bcrypt、CLI 工具（重置密码 / 资产编号迁移 / 全库复制）
- [x] 16 组路由 134 端点、27 张表、26 权限点、响应契约与全部业务行为保持不变；Vue3 前端零改动
- [x] e2e 测试移植为 `backend/scripts/e2e.py`（29 组 200 项通过）；文档同步更新（README / DEPLOY / CONFIG / DEV / 集成规范）

## 待开发计划

- [ ] **P2-1 SSO**（方案 A：共享密钥 + 统一 claims）— 见 [docs/AMS-YIDESK-INTEGRATION.md](docs/AMS-YIDESK-INTEGRATION.md)
- [ ] **P2-2 反向回调**（YiDesk → AMS，第二阶段）
- [ ] YiDesk 侧配套改造 Y1–Y5（非 AMS 负责，供参考，见打通规范 §7）

## 迭代批次存档

### 2026-12-31 开源前代码审计与快照恢复修复

- [x] 从快照恢复后核对前后端一致性：补回报表中心保修临期 / 闲置资产清单、`StatCards` / `ModuleCard`、系统设置页签、侧边栏 140px、字号 Token、列宽与 `useBreakpoint` 列显隐，重新构建 `web/dist`
- [x] 安全加固：补齐资产编辑 / 删除、附件列表 / 上传 / 删除、二维码标签、采购驳回、看板与报表的部门数据权限（`managed_depts`）校验；附件删除改为仅按文件名清理上传目录内文件
- [x] 安全加固：Webhook 发送固定到已校验的公网 IP 并保留 Host / TLS SNI（防 DNS rebinding）；登录增加单 IP 失败限流与不存在的账号也执行 bcrypt 比对（防用户名枚举）；JSON 请求体 2MB / 其他 25MB 上限；全局 `X-Frame-Options` / `Referrer-Policy` / `Permissions-Policy`
- [x] 安全加固：审计日志敏感字段正则覆盖 `*_secret` / `*_key` / `*_pass` / `token` 等键名；JWT 强制校验 `exp/iat/jti/id`；系统管理员角色分配 / 修改 / 重置密码仅限系统管理员
- [x] 安全加固：`/uploads` 附件与盘点照片改为登录鉴权访问（登录时下发 HttpOnly Cookie，API 仍只认 Bearer；登出清除 Cookie；需 `asset:view` 或 `inventory:manage` 权限）
- [x] 清理历史残留：移除旧 Node 后端 `server/` 与缓存目录；`.gitignore` 补齐 `config.yaml`、`backend/data`、`backend/uploads`、`web/dist`、`__pycache__`、`.pytest_cache`、WAL 文件
- [x] 文档与截图对齐：重新采集 `docs/screenshots/` 22 张 1440×810 界面实拍；修正 README 监听地址与系统设置入口说明、CONFIG 分管部门说明；e2e Webhook 用例改为公网 IP 字面量，避免依赖外部 DNS

### 2026-12-28 后端技术栈迁移 Python

- 新增 `backend/`（FastAPI + SQLAlchemy）：core（config / clock / security / sql / respond / deps）、models（27 表 + 自动补列）、services（折旧 / 备份 / 提醒 / IM / 邮件 / YiDesk / Excel / 种子）、api（16 组路由）、jobs（APScheduler）、cli（reset_password / migrate_asset_no / copy_db）
- 新增 `config.example.yaml`、`backend/requirements.txt`、`backend/scripts/e2e.py`
- 移除旧 Node 后端 `server/`；SQLite 数据文件迁移至 `backend/data/ams.db`，附件迁移至 `backend/uploads/`
- 文档同步：README / DEPLOY / CONFIG / DEV / 集成规范改为 Python 路径与命令

### 2026-12-28 界面按设计规范收尾（批次三）

- 抽取 `StatCards.vue`，Dashboard / ReportCenter 共用
- 21 个列表页补 `el-empty` 空状态（无数据态 / 筛选态两套指导文案）
- 新增 `.col-sm-hide` 移动端隐藏类（9 个页面 20 个次要列）；表格单元格内边距 12px → 8px
- 收敛 9 个后台 / 系统列表页列宽，1440 视口下表格无横向滚动
- 实测：弹窗宽度 480/560/720、操作列不换行、768px 移动端弹窗不溢出 / 筛选栏折行 / 次要列隐藏

### 2026-12-28 文档体系完善

- 重写 README，按 YiDesk 文档格式组织
- 新增 DEPLOY / CONFIG / DEV / CHANGELOG 文档
- 采集 22 张界面截图（登录页、看板、台账、盘点、报表、系统管理、员工门户）

### 2026-12-27 YiAsset × YiDesk 打通 + 前端设计规范

- 按 [docs/AMS-YIDESK-INTEGRATION.md](docs/AMS-YIDESK-INTEGRATION.md) 实施 AMS 侧 P0/P1 全部改造
- 资产编号规则、API Key、开放接口、报修推送 outbox
- 前端设计规范 v1.0 落地（tokens / 三档弹窗 / 操作列 / 分页）

### 2026-12 第四/五批增强

- 体验完善与流程权限深化（见上方路线图）

### 2026-11 核心版与增强批次

- 核心全生命周期流程 + A/B/C/D 增强批次

## 附录：验证记录

- 2026-12-31：隔离副本全新数据库运行 `cd backend && python scripts/e2e.py`，29 组 **200 项通过 / 0 失败**（服务日志无 ERROR / Traceback）；`pytest` 15 项通过；前端 `npm run build` 通过；1440 / 1920 视口全部列表表格无横向滚动、无单元格换行，侧边栏 140px（Logo 图标 11px / 文字 41px，菜单图标 13px / 文字 42px）
- 2026-12-28：隔离副本（全新数据库）运行 `cd backend && python scripts/e2e.py`，29 组 **200 项通过 / 0 失败**（服务日志无 ERROR / Traceback）
- 2026-12-28：CLI 冒烟（隔离副本）：`reset_password` 重置成功、`migrate_asset_no --dry-run` 输出对照表、`copy_db` 27 表逐表行数一致
- 2026-12-28：OpenAPI 核对 16 组 134 个端点；`compileall` 通过；MySQL DDL 经 `CreateTable(...).compile(dialect=mysql.dialect())` 编译验证
- 文档数字与代码核对：16 组路由、134 个端点、27 张表、26 个权限点、28 个前端页面（含登录页）
- 2026-12-28：界面规范验收（1440 / 768 视口）：18 个后台与系统列表页表格无横向滚动、操作列不换行；弹窗宽度落在 480/560/720；移动端筛选栏折行、次要列隐藏、弹窗不溢出
