# YiAsset 开发指南

> 面向要读代码或二次开发的人：目录结构、核心模块实现逻辑、数据模型与测试。使用与配置见 [README.md](../README.md) 和 [CONFIG.md](CONFIG.md)，部署见 [DEPLOY.md](DEPLOY.md)，前端规范见 [AMS-FRONTEND-DESIGN.md](AMS-FRONTEND-DESIGN.md)。

## 目录

- [技术栈与约定](#技术栈与约定)
- [目录结构](#目录结构)
- [核心模块实现逻辑](#核心模块实现逻辑)
- [数据模型](#数据模型)
- [前端结构](#前端结构)
- [测试](#测试)
- [命令行工具](#命令行工具)

## 技术栈与约定

| 层 | 选型 |
|---|---|
| Web 框架 | FastAPI + uvicorn（同步路由函数，由 Starlette 线程池执行） |
| ORM / 访问 | SQLAlchemy 2.x（声明式模型 + 原生 `?` 占位 SQL 经 `core/sql.py` 转命名参数，方言无关） |
| 数据库 | SQLite（默认，`backend/data/ams.db`）/ MySQL 8.x（`pymysql`） |
| 定时任务 | APScheduler `BackgroundScheduler`（进程内，必须单 worker） |
| 认证 | PyJWT（HS256，12h）+ bcrypt 口令哈希（rounds=10，72 字节截断） |
| 配置 | 仓库根 `config.yaml`（`config.example.yaml` 为模板），环境变量 `AMS_*` 覆盖 |
| 前端 | Vue 3 + Vite + Element Plus + Pinia，构建产物 `web/dist` 由后端静态托管 |

约定：

- 统一响应 `{code, msg, data}`，分页 `{list, total}`；业务错误抛 `BizError(msg)` → HTTP 200 且 `code: 1`（与前端拦截器一致），认证/权限/不存在返回 401 / 403 / 404
- 时间统一为本地时间字符串 `YYYY-MM-DD HH:MM:SS`（`core/clock.py`），不使用数据库日期函数
- 每个请求一个数据库会话（`core/deps.py: get_db`），成功即提交、异常回滚
- 业务 SQL 同时兼容 SQLite 与 MySQL：DDL 由模型生成，查询用 `?` 占位并避免方言专有函数

## 目录结构

后端 FastAPI 分层（core / models / services / api / jobs / cli）+ 前端 Vue3 单页，关键文件与职责如下：

```
YiAsset/
├── config.example.yaml         # 配置模板（复制为 config.yaml 使用；jwt_secret 必须修改）
├── config.yaml                 # 本机配置（不入库，.gitignore 忽略）
├── backend/
│   ├── requirements.txt        # 运行依赖
│   ├── requirements-dev.txt    # 开发依赖（pytest）
│   ├── app/
│   │   ├── main.py             # create_app：lifespan（密钥校验 → 建引擎 → 建表 → 种子 → 数据迁移 → 上传目录 → 启动调度）、审计中间件、异常处理、/uploads 静态托管、web/dist SPA 回退
│   │   ├── __main__.py         # python -m app：按 config.yaml 的 host/port 启动 uvicorn（单 worker）
│   │   ├── core/
│   │   │   ├── config.py       # AppConfig / load_config：config.yaml + AMS_* 环境变量；BACKEND_DIR / DATA_DIR / UPLOADS_DIR / BACKUP_DIR
│   │   │   ├── clock.py        # now_str / today_str / days_ago_str / parse_date / diff_days 等时间工具
│   │   │   ├── security.py     # bcrypt 哈希校验、JWT 签发与解析、密码策略、API Key 生成与 SHA-256
│   │   │   ├── sql.py          # all_rows / one_row / scalar / run / insert：? 占位转命名参数，SQLite/MySQL 通用
│   │   │   ├── respond.py      # ok / page_resp / page_of / BizError / parse_int / js_round / round2 / path_id
│   │   │   └── deps.py         # get_db / get_current_user / require_perm(code) / require_scope / 部门分管范围
│   │   ├── models/
│   │   │   ├── database.py     # engine / SessionLocal / init_engine / get_engine / create_session（SQLite 启用 WAL 与外键）
│   │   │   ├── system.py       # sys_user / sys_role / sys_permission / sys_role_permission / sys_dept / sys_log / sys_setting
│   │   │   ├── asset.py        # asset_category / storage_area / asset / asset_flow / asset_attachment / notice
│   │   │   ├── flow.py         # asset_borrow / asset_transfer / repair_order / return_request / scrap_record
│   │   │   ├── consumable.py   # consumable / consumable_record / inventory_task / inventory_item / inventory_diff / purchase_order
│   │   │   ├── integration.py  # message / api_key / outbox
│   │   │   ├── migrations.py   # COLUMNS 补列清单、ensure_columns()、init_schema()、run_data_migrations()
│   │   │   └── __init__.py     # 导出全部 27 个模型
│   │   ├── services/
│   │   │   ├── helpers.py      # 单号生成、资产编号、流转记录、站内通知、部门数据权限
│   │   │   ├── depreciation.py # 年限平均法折旧计算（js_round 对齐 JS 取整）
│   │   │   ├── settings.py     # 系统设置键值读写
│   │   │   ├── seed.py         # 种子数据（3 角色 / 26 权限点 / 6 账号 / 分类 / 区域 / 31 台资产 / 示例单据）
│   │   │   ├── overdue.py      # 逾期 / 到期 / 保修提醒扫描
│   │   │   ├── backup.py       # 自动备份（SQLite 在线备份 / mysqldump），保留 backup_keep 份
│   │   │   ├── im.py           # 企业微信 / 钉钉 / 飞书 Webhook 推送 + SSRF 防护
│   │   │   ├── mail.py         # SMTP 邮件通知
│   │   │   ├── yidesk.py       # YiDesk 建单推送 + outbox 重试
│   │   │   └── excel.py        # Excel 导入导出（openpyxl）
│   │   ├── api/                # 16 组路由，共 134 个端点
│   │   │   ├── __init__.py     # api_router 汇总
│   │   │   ├── auth.py         # 登录 / 登出 / 当前用户 / 改密 / 资料
│   │   │   ├── sys.py          # 系统管理（部门/用户/角色/权限/分类/区域/公告/日志/设置/API Key/备份/用户导入）
│   │   │   ├── portal.py       # 员工门户（资产查询/领用/我的资产/签收/我的申请/我的审批/报修/归还/耗材）
│   │   │   ├── assets.py       # 资产台账（CRUD/导入导出/二维码/附件）
│   │   │   ├── borrows.py      # 领用审批与发放
│   │   │   ├── transfers.py    # 调拨与转移审批
│   │   │   ├── repairs.py      # 维修工单（受理/完成/转报废/重试 YiDesk 同步）
│   │   │   ├── returns.py      # 归还验收
│   │   │   ├── scraps.py       # 报废申请与审批
│   │   │   ├── inventory.py    # 资产盘点（任务/核对/盘盈/差异处理/拍照/导出/离职异动盘点）
│   │   │   ├── dashboard.py    # 数据看板统计
│   │   │   ├── reports.py      # 报表中心（部门统计/增长/折旧/维修费用/闲置/保修）
│   │   │   ├── purchases.py    # 采购申请 / 审批 / 验收入库
│   │   │   ├── consumables.py  # 耗材台账 / 出入库 / 记录
│   │   │   ├── open.py         # 开放只读接口（X-API-Key）
│   │   │   └── messages.py     # 站内消息
│   │   ├── jobs/scheduler.py   # 三个定时任务：overdue（6h）、backup（24h）、outbox（60s），启动即各执行一次
│   │   └── cli/
│   │       ├── reset_password.py    # 忘记管理员密码时重置（交互输入或 AMS_RESET_* 环境变量）
│   │       ├── migrate_asset_no.py  # 旧资产编号 → 前缀-序号 迁移（备份 + CSV，支持 --dry-run）
│   │       └── copy_db.py           # 全库数据复制到目标库（SQLite → MySQL 迁移）
│   ├── scripts/e2e.py          # 端到端 API 冒烟测试（29 组 200 项）
│   ├── data/                   # ams.db（运行时生成）+ backups/
│   └── uploads/                # attachments/ + inventory/（运行时生成）
├── web/
│   ├── dist/                   # 前端构建产物（npm run build 生成，后端托管）
│   └── src/
│       ├── api/index.js        # axios 封装（token 注入 / 401 跳登录）
│       ├── stores/             # auth（登录态 / 权限 / 首页路由）、msg（站内消息轮询）
│       ├── router/index.js     # 路由 + 权限守卫（meta.perm）
│       ├── layouts/            # AdminLayout（按权限过滤菜单）、PortalLayout
│       ├── components/         # MsgBell、ProfileDialog、QrScanner、StatusTag、TablePager、StatCards
│       ├── utils/              # status.js（全部状态映射）、pager.js（分页常量）
│       ├── styles/             # tokens.css（设计 Token）、styles.css
│       └── views/              # Login + portal（8 页）+ admin（11 页）+ system（8 页）
├── docs/                       # 专题文档 + screenshots/
├── README.md                   # 功能总览、快速开始、架构、权限、API 与常见问题
├── CHANGELOG.md                # 开发历程、待办计划与批次存档
└── .gitignore
```

## 核心模块实现逻辑

| 模块 | 实现逻辑 |
|---|---|
| **资产状态机** | `in_stock`（在库）→ `in_use`（在用）⇄ `repair`（维修中）/ `return_pending`（待归还验收）/ `scrap_pending`（报废审批中）→ `scrapped`（已报废）；领用发放后转为在用，归还验收回库，报废审批通过后销账；每次状态变更同步写入 `asset_flow` 流转时间线 |
| **认证与权限** | `core/deps.py: get_current_user` 解析 JWT（12h，载荷 `id/iat/exp/jti`）并加载 `role_code` / `permissions` / `managed_depts`；`require_perm(code)` 依赖对 `sys_admin` 直通，其余按权限点校验；`get_user_permissions` 对 `sys_admin` 返回全部权限点；前端 `router.beforeEach` + `hasPerm` 双重拦截 |
| **部门数据权限** | `services/helpers.py` 生成列表过滤条件；写操作前校验部门归属；分管列表来自 `sys_user.managed_dept_ids` |
| **多级审批流** | `approval_multi_level=on` 时领用 / 转移申请先写 `current_stage=dept` 与 `dept_approver_id`（部门 `leader_user_id`，未设置或为本人则跳过），负责人通过后进入资产管理员审批（`current_stage=admin`） |
| **资产编号** | 前缀取分类 `no_prefix` → 回溯根分类 → 退 `OTH`；按前缀独立流水，`PREFIX-0001` 起，跳过已占用编号；校验正则 `^[A-Z]{2,6}-\d{4,5}$` |
| **折旧** | `services/depreciation.py`：月折旧 = 原值 × (1 − 残值率) ÷ (年限 × 12)，年限默认 5、残值率默认 0.05；已计提月数封顶 年限 × 12；报废资产以报废日封顶；`accumulated_at_month` 用于折旧趋势；取整用 `js_round` 保持与原 JS 版一致 |
| **盘点** | 建任务时按范围（all/category/area/user）快照 `inventory_item`；核对结果 pending/normal/abnormal/missing；完成时生成 `inventory_diff`（missing/abnormal/surplus）；差异处理：`recovered` 恢复在册、`scrap_apply` 转报废审批、`closed` 关闭；禁用用户触发 `create_user_inventory` |
| **采购** | 申请 `purchase_order` → `purchase:approve` 审批 → `receive` 按 `actual_qty` 批量建档（自动编号 + 折旧参数）并写入流转记录 |
| **通知与提醒** | 站内消息 `message` + `notify_role_with_im`（站内 + IM 群 + 邮件异步发送）；`jobs/scheduler.py` 的 `overdue` 任务启动即扫描、此后每 6h：逾期（`overdue_notified`）/ 到期前 3 天（`pre_notified`）/ 保修 30 天（`warranty_notified`）各自防重 |
| **备份** | `services/backup.py`：SQLite 用 `sqlite3.Connection.backup` 在线备份，MySQL 调用 `mysqldump`；目录 `backend/data/backups/`，保留 `backup_keep`（默认 14）份；启动即备份一次，此后每 24h；设置页下载时实时生成新备份 |
| **审计** | `main.py: audit_middleware` 在请求入口快照路径 / 方法 / 请求体 / IP / UA，响应返回后把写操作与登录行为提交给 `ThreadPoolExecutor` 落库（避免与请求会话争用 SQLite 写锁）；`password` / `old_password` / `new_password` 脱敏，detail 截断 2000 字符 |
| **YiDesk 推送** | 报修成功后调用 `services/yidesk.py`（8s 超时）；失败写 `outbox`（kind=repair_push）；`outbox` 任务每 60s 处理，最多 5 次；成功回写 `yidesk_ticket_id/no/url` 与 `sync_status` |
| **开放接口** | `core/deps.py: api_key` 依赖 SHA-256 比对 `X-API-Key` 并校验 `enabled`；`require_scope('asset:read')`；`api/open.py` 查询资产 + 折旧计算返回，查询写入流转留痕 |
| **登录安全** | 连续 5 次失败锁定 10 分钟（`failed_attempts` / `locked_until`）；密码策略 ≥8 位含字母数字；登录失败写 `sys_log`（含 IP 与原因） |

## 数据模型

共 27 张表，SQLAlchemy 模型定义在 `backend/app/models/`（按域拆文件，`__init__.py` 汇总）；启动时 `init_schema()` 建缺失表、`ensure_columns()` 按 `migrations.py: COLUMNS` 自动补齐旧库新增列。

| 分组 | 表 |
|---|---|
| 组织与权限 | `sys_user`、`sys_role`、`sys_permission`、`sys_role_permission`、`sys_dept`、`sys_log`、`sys_setting` |
| 资产台账 | `asset_category`、`storage_area`、`asset`、`asset_flow`、`asset_attachment`、`notice` |
| 业务流程 | `asset_borrow`、`asset_transfer`、`repair_order`、`return_request`、`scrap_record` |
| 盘点与采购耗材 | `inventory_task`、`inventory_item`、`inventory_diff`、`purchase_order`、`consumable`、`consumable_record` |
| 通知与集成 | `message`、`api_key`、`outbox` |

核心字段说明：

- `asset`：`asset_no`、`name`、`category_id`、`brand`、`model_spec`、`sn`、`purchase_date`、`price`、`supplier`、`status`、`owner_user_id`、`dept_id`、`area_id`、`warranty_until`、`warranty_notified`、`depreciation_years`、`residual_rate`、`depreciation_start`
- `asset_borrow` / `asset_transfer`：含多级审批字段 `current_stage`、`dept_approver_id`、`dept_approve_time`、`dept_approve_remark`；借用单含 `overdue_notified`、`pre_notified`
- `sys_user`：`failed_attempts`、`locked_until`、`last_login_at`、`managed_dept_ids`
- `sys_dept`：`leader`、`leader_user_id`（多级审批负责人）
- `repair_order`：`yidesk_ticket_id`、`yidesk_ticket_no`、`yidesk_ticket_url`、`sync_status`
- `scrap_record`：`disposal_type`、`disposal_income`、`approve_status`、`from_status`

资产状态机：

```
在库 in_stock → 在用 in_use ⇄（转移 / 调拨 / 维修 repair / 待归还验收 return_pending）
                → 归还回库 in_stock / 报废审批中 scrap_pending → 已报废 scrapped
```

## 前端结构

- **路由**：`/login`；`/portal/*`（员工门户 8 页）；`/admin/*`（资产管理员 11 页）；`/system/*`（系统管理员 8 页）；`router.beforeEach` 按 `meta.perm` 与角色拦截
- **布局**：`AdminLayout` 按角色与权限过滤菜单（`SYS_MENUS` / `ADMIN_MENUS`），`PortalLayout` 为员工端导航
- **公共组件**：`StatusTag`（状态标签，映射集中在 `utils/status.js`）、`TablePager`（统一分页，常量在 `utils/pager.js`）、`StatCards`（看板统计卡片）、`MsgBell`（站内消息轮询）、`ProfileDialog`、`QrScanner`（手机摄像头扫码）
- **样式**：`styles/tokens.css` 定义设计 Token（`main.js` 中最先引入），弹窗宽度统一三档 `dlg-sm / dlg-md / dlg-lg`，操作列统一 `.row-actions`；规范详见 [AMS-FRONTEND-DESIGN.md](AMS-FRONTEND-DESIGN.md)

## 测试

```bash
cd backend && python scripts/e2e.py     # 29 组 200 项，0 失败
cd backend && python -m pytest tests -q  # 单元测试（不依赖数据库与网络）
```

要求：后端已启动（默认 `http://localhost:3000`，可用 `E2E_BASE` 指定）且使用**全新数据库**；脚本内部分分段会直接读写同一数据库（模拟定时任务触发、回拨资产时间）并内置 YiDesk Mock 服务（127.0.0.1:18999），需在 `backend` 目录执行并读取同一份 `config.yaml`。

覆盖主题（29 组）：

- 核心流程（1–12）：三角色登录 · 权限隔离 · 员工查询与领用流程 · 管理员审批发放 · 归还流程 · 转移申请与调拨 · 盘点（含扫码） · 维修工单 · 系统管理 · 消息与二维码 · Excel 导入导出 · 安全与锁定
- 增强批次（13–21）：折旧管理（A1） · 报废审批流（A2） · 盘点差异闭环（B2） · 报表中心（D1） · 采购入库流程（A3） · 离职异动盘点（B3） · 调拨签收与撤销（B4） · 资产附件（C2） · 闲置资产识别（C3）
- 回归与打通（22–29）：审查修复回归 · 二轮排查回归 · 已知边界修复回归 · IM 消息推送 · 耗材管理 · 第四/五批回归 · 三轮排查回归 · AMS×YiDesk 打通

> 说明：测试脚本会写入并清理测试数据；请勿在生产数据库上运行。`requirements-dev.txt` 另含 `pytest`，可用于补充单元测试。

## 命令行工具

均在 `backend` 目录执行，读取仓库根 `config.yaml`：

| 命令 | 用途 |
|---|---|
| `python -m app` | 启动服务（uvicorn，单 worker） |
| `python -m app.cli.reset_password` | 重置用户密码并解锁（交互输入；非交互用 `AMS_RESET_USERNAME` / `AMS_RESET_PASSWORD`） |
| `python -m app.cli.migrate_asset_no [--dry-run]` | 旧资产编号迁移为 `前缀-序号`（先备份、输出对照 CSV） |
| `python -m app.cli.copy_db --target <URL> [--truncate]` | 复制当前库全部 27 张表到目标库（SQLite → MySQL 迁移） |
