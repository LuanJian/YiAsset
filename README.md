# YiAsset

企业固定资产**全生命周期**（入库 → 领用 → 使用 → 转移/维修 → 归还 → 报废 → 盘点）统一管理入口，内置三种角色、前后端分离、开箱即用。

## 命名含义

**YiAsset = 易（Yì）+ Asset（资产）**。易，取「简易、便捷」之意——把固定资产的台账、领用、盘点、折旧与报废审批收进一个入口，让非财务同事也能一看就懂、一用就会。界面与产品名统一使用 **YiAsset**，中文语境下亦称「易资产」。

> 姊妹项目：[YiDesk](https://github.com/LuanJian/YiDesk)（易服务台）管 IT 工单与运维（服务侧），YiAsset 管固定资产台账与流程（财务侧）。两者通过开放 API 轻量打通（资产编号互认、报修自动建 YiDesk 工单、工单详情反查资产财务信息），打通规范见 [docs/AMS-YIDESK-INTEGRATION.md](docs/AMS-YIDESK-INTEGRATION.md)。

---

## 目录

- [命名含义](#命名含义)
- [系统亮点](#系统亮点)
- [功能总览](#功能总览)
- [界面预览](#界面预览)
- [快速开始与部署](#快速开始与部署)
- [系统架构](#系统架构)
- [岗位权限分级](#岗位权限分级)
- [API 概览](#api-概览)
- [测试](#测试)
- [常见问题](#常见问题)
- [文档索引](#文档索引)

## 系统亮点

> 为什么是 YiAsset——

- **一个进程跑完整套系统**：FastAPI（uvicorn）单进程承载 API + 定时任务（APScheduler：逾期提醒 / 自动备份 / YiDesk Outbox 重试）+ 前端静态托管，一个端口部署完；SQLAlchemy 2.x 访问数据库，默认 SQLite 零配置，改 `config.yaml` 的 `database_url` 即可切 MySQL
- **资产全生命周期闭环**：在库 → 在用 ⇄（转移 / 调拨 / 维修 / 待验收）→ 归还回库 / 报废；每一步写入流转时间线并自动留痕审计
- **三端角色 + 26 个权限点**：系统管理员 / 资产管理员 / 企业员工，前端路由守卫 + 后端权限点双重校验，菜单按权限过滤；支持部门资产管理员按分管部门过滤
- **财务口径内置**：年限平均法折旧（月折旧 / 累计折旧 / 净值实时计算，报废按报废日封顶计提）；报表中心覆盖部门统计、增长与折旧趋势、维修费用 TOP10、闲置资产与保修临期
- **双确认机制**：调拨给使用人需接收人签收（未签收可撤销）；采购需系统管理员审批后才能到货验收入库
- **盘点闭环**：按范围快照建任务 → 扫码枪 / 手动核对 → 盘盈登记 → 差异处理单（找回 / 转报废 / 关闭）→ 导出；禁用员工账号自动发起离职异动盘点
- **与 YiDesk 打通**：资产编号 `前缀-序号`、服务间 API Key、开放只读接口、报修自动推送 YiDesk 建单（失败进 outbox 重试，不阻塞本地流程）
- **质量有底**：29 组、200 项端到端 API 冒烟断言全部通过；bcrypt 密码哈希、登录失败锁定、弱密码拦截、参数绑定、写操作审计

## 功能总览

> 功能按使用场景分组；设计文档与打通规范见 [文档索引](#文档索引)。

### 资产全生命周期

| 模块 | 说明 |
|---|---|
| **资产台账** | 增删改查、Excel 批量导入导出（模板 + 逐行错误报告）、二维码标签批量打印、全生命周期流转时间线、**折旧信息（净值 / 累计折旧 / 月折旧）** |
| **领用申请与审批** | 员工提交领用申请 → 资产管理员审批 → 发放；申请进度时间线跟踪；重复申请拦截 |
| **多级审批流**（可配置开关） | 开启后员工领用 / 转移申请先经部门「审批负责人」审批，通过后转资产管理员；负责人在员工端「我的审批」处理；负责人未设置或为本人时自动跳过 |
| **资产调拨** | 管理员调拨（立即生效）+ 员工转移申请审批；调拨给使用人后**接收人签收确认**（员工端「我的资产」一键签收），管理员可撤销未签收调拨 |
| **维修工单** | 受理 → 完成（登记费用）/ 转报废；报修自动推送 YiDesk 建单（可选，见「集成与开放能力」） |
| **归还验收** | 员工发起归还 → 管理员验收（指定回库区域）/ 拒绝 |
| **报废管理** | 资产管理员提交报废申请 → 系统管理员审批（`scrap:approve`）；处置方式：报废 / 出售 / 捐赠 / 置换，处置收入登记，拒绝自动恢复资产状态 |
| **资产附件** | 资产详情上传照片 / 发票 / 文档（≤10MB，类型白名单：图片 / PDF / Word / Excel / Zip），详情页预览与管理 |
| **保修期管理** | 保修截止日字段；到期前 30 天自动站内 + IM 提醒使用人与管理员（每资产一次）；报表中心保修临期 / 已过保清单；看板待办 |

### 采购、盘点与耗材

| 模块 | 说明 |
|---|---|
| **采购管理** | 采购申请 → 系统管理员审批 → 到货验收入库（按数量批量建档，自动编码，登记折旧参数） |
| **资产盘点** | 按范围（全部 / 分类 / 区域 / 使用人）快照建任务、扫码枪扫描 / 手动核对、异常标记（位置异常可同步更正台账）、**盘盈登记、差异处理单（找回 / 转报废 / 关闭）、结果导出**、盘点拍照留痕 |
| **离职异动盘点** | 禁用员工账号时自动创建其名下资产专项盘点任务 |
| **耗材管理** | 耗材台账（数量型库存 + 告警阈值）、入库 / 发放登记、出入库记录；员工端**自助领用**（扣减库存、库存不足拦截）、我的领用记录；库存告警进看板待办 |

### 员工门户

| 模块 | 说明 |
|---|---|
| **账号与资料** | 登录、个人资料维护、修改密码 |
| **通知公告** | 查看已发布公告 |
| **资产查询** | 查询可领用资产并一键申请领用；手机摄像头扫码（html5-qrcode，需 HTTPS / localhost 环境，扫码枪 / 手动输入不受限） |
| **我的资产** | 查看名下资产；发起转移 / 报修 / 归还申请；接收调拨签收确认 |
| **我的申请** | 领用 / 转移 / 报修 / 归还 / 耗材申请进度时间线 |
| **我的审批** | 多级审批开启后，部门审批负责人处理待审批的领用 / 转移申请 |
| **耗材自助** | 浏览可领用耗材、自助领用、我的领用记录 |

### 看板、报表与提醒

| 模块 | 说明 |
|---|---|
| **数据看板** | 状态分布、分类占比、近 7 天申请趋势、待办事项（含报废待审批、库存告警、保修临期）、系统概况 |
| **报表中心** | 部门资产统计（可导出）、资产增长趋势、折旧趋势、维修费用 TOP10、**闲置资产清单**（在库超 30 / 60 / 90 / 180 天可调）、保修临期 / 已过保清单 |
| **借用到期与逾期提醒** | 服务启动及每 6 小时扫描：预计归还日前 3 天预提醒借用人；逾期未归还提醒借用人与资产管理员（每单仅提醒一次）；借用单显示「逾期 N 天」标记 |
| **IM 消息推送** | 支持企业微信 / 钉钉 / 飞书**群机器人 Webhook**（系统设置页配置，无需开放平台凭据）；新的领用 / 转移 / 维修 / 归还 / 报废 / 采购 / 盘点差异申请实时推送 IM 群；钉钉支持加签；Webhook 地址内置 SSRF 防护（仅允许公网 http/https）；支持发送测试消息 |
| **邮件通知** | SMTP 配置（支持内网邮件服务器）+ 测试发送；新待办同步邮件给对应角色下留有邮箱的用户 |

### 系统管理

| 模块 | 说明 |
|---|---|
| **组织架构** | 部门树（含部门审批负责人设置） |
| **用户与账号** | 新增 / 重置密码 / 启停用（禁用自动触发离职异动盘点，弱密码拦截：≥8 位含字母数字）；**Excel 批量导入**（部门 / 角色按名称匹配，留空密码默认 123456，逐行错误报告）；**部门资产管理员**（可指定仅分管特定部门，留空分管全部） |
| **角色权限** | 权限点勾选（26 个权限点），即时生效 |
| **资产分类** | 两级树，**数字编码（大类 2 位 + 中类 2 位）**；根分类配置编号前缀（2-6 位大写字母，子分类继承） |
| **存放区域** | 区域管理（仓库 / 办公区 / 机房等） |
| **通知公告** | 发布 / 草稿 / 置顶 |
| **操作日志** | 自动记录所有写操作（密码脱敏）；区分登录成功 / 登录失败 / 写操作，可筛选、导出 Excel（上限 1 万行）；登录失败记录 IP 与原因 |
| **系统设置** | 审批流程开关、YiDesk 对接、API Key 管理、数据备份、IM 推送、邮件通知 |
| **数据备份** | 每日自动备份（保留 14 份）+ 设置页手动备份下载 + 备份列表；恢复 = 替换 `ams.db` 后重启 |

### 集成与开放能力

| 模块 | 说明 |
|---|---|
| **服务间 API Key** | 系统设置页创建 / 启停 / 删除；`X-API-Key` 请求头认证，SHA-256 哈希存储，明文仅创建时返回一次；作用域 `asset:read` |
| **开放只读接口** | `GET /api/open/assets/{asset_no}` 返回资产财务信息含实时折旧（口径与站内一致），供 YiDesk 工单详情消费 |
| **维修单推送 YiDesk** | 系统设置开启「报修推送」并填 YiDesk 地址 + API Key 后，员工报修自动建单（`external_ref`=维修单号幂等、故障关键词映射工单分类）；失败进 outbox 队列每 60 秒重试最多 5 次，**不阻塞本地流程**；维修列表显示「IT 工单」链接或「同步失败（可重试）」 |
| **资产编号规则** | `前缀-序号`（如 `PC-0042`，正则 `^[A-Z]{2,6}-\d{4,5}$`），前缀在「资产分类」根分类上配置，按前缀独立流水；存量旧编号用一次性迁移脚本转换：`python -m app.cli.migrate_asset_no [--dry-run]`（在 `backend` 目录执行；自动备份 + 输出新旧对照 CSV 供 YiDesk 对齐） |

### 权限与安全

| 模块 | 说明 |
|---|---|
| **角色与权限** | 系统管理员 / 资产管理员 / 企业员工三角色 + 26 个权限点；前端路由守卫 + 后端权限点双重校验；菜单按权限过滤 |
| **部门资产管理员** | 可指定管理员仅分管特定部门（列表过滤 + 审批写操作双重拦截），留空分管全部 |
| **认证安全** | JWT 12h（PyJWT）+ bcrypt 哈希；密码强度策略（≥8 位、含字母数字）；连续 5 次登录失败锁定 10 分钟 + 单 IP 失败限流；登录失败记录 IP 与原因；登出 / 改密吊销旧令牌 |
| **注入与审计** | 所有查询参数绑定（防 SQL 注入）；写操作自动审计日志（密码 / 密钥脱敏）；JSON 请求体 2MB 上限 |
| **附件与上传** | 扩展名白名单 + 文件头魔数校验；附件 ≤10MB；盘点照片仅图片 ≤10MB；用户导入模板 ≤2MB；`/uploads` 访问需登录且具备资产查看 / 盘点权限 |
| **Webhook 安全** | IM Webhook 仅允许公网 http/https，拒绝 localhost / `.local` / `.internal` / 内网 IP，并固定连接已校验 IP（防 DNS rebinding） |

## 界面预览

> 按实际使用流程排列，1440×810（16:9）视口实拍，共 22 张。先览登录页：

![登录页](docs/screenshots/login.png)

<details>
<summary>查看全部界面（22 张）</summary>

<table>
  <tr>
    <td align="center"><b>登录页</b><br><img src="docs/screenshots/login.png" alt="登录页" width="100%" /></td>
    <td align="center"><b>数据看板（系统管理员）</b><br><img src="docs/screenshots/dashboard-system.png" alt="数据看板" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>数据看板（资产管理员）</b><br><img src="docs/screenshots/dashboard-asset.png" alt="数据看板" width="100%" /></td>
    <td align="center"><b>资产台账</b><br><img src="docs/screenshots/assets.png" alt="资产台账" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>资产详情（折旧信息）</b><br><img src="docs/screenshots/asset-detail.png" alt="资产详情" width="100%" /></td>
    <td align="center"><b>资产详情（生命周期时间线）</b><br><img src="docs/screenshots/asset-timeline.png" alt="生命周期时间线" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>领用审批</b><br><img src="docs/screenshots/borrows.png" alt="领用审批" width="100%" /></td>
    <td align="center"><b>资产盘点</b><br><img src="docs/screenshots/inventory.png" alt="资产盘点" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>维修工单</b><br><img src="docs/screenshots/repairs.png" alt="维修工单" width="100%" /></td>
    <td align="center"><b>采购管理</b><br><img src="docs/screenshots/purchases.png" alt="采购管理" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>耗材管理</b><br><img src="docs/screenshots/consumables.png" alt="耗材管理" width="100%" /></td>
    <td align="center"><b>报表中心</b><br><img src="docs/screenshots/reports.png" alt="报表中心" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>系统设置 · 用户管理</b><br><img src="docs/screenshots/system-users.png" alt="系统设置 · 用户管理" width="100%" /></td>
    <td align="center"><b>系统设置 · 角色权限</b><br><img src="docs/screenshots/system-roles.png" alt="系统设置 · 角色权限" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>资产分类</b><br><img src="docs/screenshots/system-categories.png" alt="资产分类" width="100%" /></td>
    <td align="center"><b>系统设置 · 操作日志</b><br><img src="docs/screenshots/system-logs.png" alt="系统设置 · 操作日志" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>系统设置 · 基础设置</b><br><img src="docs/screenshots/system-settings.png" alt="系统设置 · 基础设置" width="100%" /></td>
    <td align="center"><b>员工门户 · 首页</b><br><img src="docs/screenshots/portal-home.png" alt="员工门户首页" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>员工门户 · 资产查询</b><br><img src="docs/screenshots/portal-assets.png" alt="资产查询" width="100%" /></td>
    <td align="center"><b>员工门户 · 我的资产</b><br><img src="docs/screenshots/portal-my-assets.png" alt="我的资产" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>员工门户 · 我的申请</b><br><img src="docs/screenshots/portal-applications.png" alt="我的申请" width="100%" /></td>
    <td align="center"><b>员工门户 · 耗材领用</b><br><img src="docs/screenshots/portal-consumables.png" alt="耗材领用" width="100%" /></td>
  </tr>
</table>

</details>

## 快速开始与部署

三步上手（详细步骤见 [docs/DEPLOY.md](docs/DEPLOY.md)）：

```bash
# ① 配置：复制示例并改 jwt_secret（与示例值相同会拒绝启动）
cp config.example.yaml config.yaml
#    编辑 config.yaml：jwt_secret 改成随机长字符串（≥32 字符）
#    python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# ② 后端：安装依赖并启动（首次启动自动建库 + 灌入种子数据，要求 Python ≥ 3.10）
cd backend && python3 -m pip install -r requirements.txt
python -m app                               # http://localhost:3000（按 config.yaml 的 host/port）

# ③ 前端：开发模式（可选；生产模式由后端托管 web/dist）
cd web && npm install && npm run dev         # http://localhost:5173（代理 /api → 3000）

# ④ 生产构建：构建前端产物后只需运行后端
cd web && npm run build
cd ../backend && python -m app               # 浏览器访问 http://localhost:3000
```

> [!IMPORTANT]
> 正式部署前至少改两项：
>
> - `jwt_secret`（`config.yaml`，或环境变量 `AMS_JWT_SECRET` 覆盖）：随机长字符串（≥32 字符）。随仓库公开的示例值人人可见，凭它可伪造登录令牌，与示例相同会直接拒绝启动。可用 `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` 生成
> - 演示账号密码：登录后立即修改 `admin` / `assetmgr` 等账号密码（演示密码均为 `123456`）
>
> 默认监听 `0.0.0.0:3000`（所有网卡，便于局域网访问）；如只在本机使用，请把 `config.yaml` 的 `host` 改为 `127.0.0.1`。生产环境建议通过 Nginx 反向代理并启用 HTTPS，同时务必修改默认密码与 `jwt_secret`。

演示账号（密码均为 `123456`）：

| 账号 | 角色 | 登录端 |
|---|---|---|
| `admin` | 系统管理员 | 后台 `/system` |
| `assetmgr` | 资产管理员 | 后台 `/admin` |
| `zhangsan` / `lisi` / `wangwu` / `zhaoliu` | 企业员工 | 员工门户 `/portal` |

IM 推送默认关闭：系统管理员在「系统设置」中配置群机器人 Webhook 地址即可启用（企业微信 / 钉钉 / 飞书）。

完整部署内容见 **[docs/DEPLOY.md](docs/DEPLOY.md)**：

- **生产部署**：环境要求、`config.yaml` 必改项、systemd 常驻、Nginx 反向代理、部署验证清单
- **数据备份与恢复**：自动备份策略、手动备份下载、恢复步骤
- **升级与迁移**：启动自动补列、SQLite → MySQL、资产编号迁移脚本、重置演示数据
- **安全建议**：默认密码、密钥、上传目录与端口暴露

端到端 API 冒烟测试：`cd backend && python scripts/e2e.py`（29 组 200 项，需服务已启动且使用全新数据库）。

## 系统架构

```
┌──────────────────────── 单进程 (uvicorn / FastAPI :3000) ────────────────────┐
│                                                                            │
│  ┌─────────┐   ┌──────────────┐   ┌──────────────────────────────────┐    │
│  │ Vue3 前端│   │  FastAPI API │──▶│  api/ 16 组业务路由               │    │
│  │ web/dist│   │  /api/*      │   │  auth/sys/portal/assets/...       │    │
│  └─────────┘   └──────┬───────┘   └────────────┬─────────────────────┘    │
│                       │                        │                          │
│                       ▼                        ▼                          │
│  ┌──────────────────────────────┐   ┌─────────────────────────────────┐  │
│  │ core/ 认证/权限/审计/配置      │   │ services/ 折旧/通知/IM/邮件/备份  │  │
│  └──────────────┬───────────────┘   └────────────────┬────────────────┘  │
│                 ▼                                    ▼                   │
│  ┌────────────────────────────────────────────────────────────────────┐  │
│  │ SQLAlchemy 2.x · 27 张表 · SQLite（backend/data/ams.db + WAL）或 MySQL │  │
│  └────────────────────────────────────────────────────────────────────┘  │
│                                                                            │
│  定时任务（APScheduler）：逾期/到期/保修提醒（启动 + 每 6h）· 自动备份（启动 + │
│  每 24h）· YiDesk Outbox 重试（每 60s，最多 5 次）                             │
└────────────────────────────────────────────────────────────────────────────┘
```

**一次领用与归还的完整数据流：**

```
员工在门户提交领用申请
  → POST /api/portal/borrow-applies
    （多级审批开启时先进入部门审批负责人「我的审批」，通过后再转资产管理员）
  → 资产管理员在 /admin/borrows 审批通过 → 发放（资产状态 在库 → 在用）
  → 写入 asset_flow 流转记录 + 站内消息 + IM 群 / 邮件通知
  → 到期前 3 天预提醒借用人；逾期后每 6 小时扫描提醒（每单一次）
  → 员工发起归还 → 管理员验收（指定回库区域）→ 资产回库 在库
```

## 岗位权限分级

三种内置角色（`sys_admin` / `asset_admin` / `employee`）对应 26 个权限点。权限点定义于 `backend/app/services/seed.py`，可在「系统设置 → 角色权限」页签勾选调整、即时生效；系统管理员恒为全量权限。菜单与接口按权限点双重校验（前端路由守卫 + 后端 `require_perm`）。

| 模块 / 操作 | 系统管理员 sys_admin | 资产管理员 asset_admin | 企业员工 employee |
|---|---|---|---|
| 数据看板 `dashboard:view` | ✓ | ✓ | ✗ |
| 报表中心 `dashboard:view` | ✓ | ✓ | ✗ |
| 资产台账-查看 `asset:view` | ✓ | ✓ | ✗ |
| 资产台账-新增 / 编辑 / 删除 `asset:create` `asset:update` `asset:delete` | ✓ | ✓ | ✗ |
| 资产导入导出 `asset:io` | ✓ | ✓ | ✗ |
| 二维码标签 `asset:tag` | ✓ | ✓ | ✗ |
| 领用审批 `borrow:approve` / 资产发放 `borrow:issue` | ✓ | ✓ | ✗ |
| 转移调拨 `transfer:manage` | ✓ | ✓ | ✗ |
| 维修工单 `repair:manage` | ✓ | ✓ | ✗ |
| 归还验收 `return:accept` | ✓ | ✓ | ✗ |
| 报废管理 `scrap:manage` | ✓ | ✓ | ✗ |
| 报废审批 `scrap:approve` | ✓ | ✗ | ✗ |
| 采购申请与验收 `purchase:manage` | ✓ | ✓ | ✗ |
| 采购审批 `purchase:approve` | ✓ | ✗ | ✗ |
| 耗材管理 `consumable:manage` | ✓ | ✓ | ✗ |
| 资产盘点 `inventory:manage` | ✓ | ✓ | ✗ |
| 系统设置 `setting:manage` | ✓ | ✗ | ✗ |
| 组织架构 `dept:manage` | ✓ | ✗ | ✗ |
| 用户管理 `user:manage` | ✓ | ✗ | ✗ |
| 角色权限 `role:manage` | ✓ | ✗ | ✗ |
| 资产分类 `category:manage` | ✓ | ✗ | ✗ |
| 存放区域 `area:manage` | ✓ | ✗ | ✗ |
| 通知公告 `notice:manage` | ✓ | ✗ | ✗ |
| 操作日志 `log:view` | ✓ | ✗ | ✗ |
| 员工门户（领用 / 转移 / 报修 / 归还 / 耗材申请、签收、我的审批） | 登录即可 | 登录即可 | 登录即可 |

> **部门资产管理员**：在用户管理中将 `managed_dept_ids` 配置为分管部门列表后，列表查询与审批写操作双重按部门过滤（留空 = 全部分管）。
>
> **多级审批负责人**：在组织架构中为部门设置审批负责人后，开启「多级审批流」开关即生效；负责人未设置或为申请人本人时自动跳过。

## API 概览

统一前缀 `/api`，认证方式 `Authorization: Bearer <JWT>`（登录与开放接口除外）。

| 分组 | 端点 | 说明 |
|---|---|---|
| 认证 | `POST /auth/login`、`POST /auth/logout`、`GET /auth/me`、`PUT /auth/password`、`PUT /auth/profile` | 登录（连续 5 次失败锁 10 分钟）/ 当前用户（含权限码）/ 改密 / 维护资料 |
| 资产台账 | `GET/POST /assets`、`GET/PUT/DELETE /assets/{id}`、`GET /assets/options`、`GET /assets/import-template`、`POST /assets/import`、`GET /assets/export`、`GET /assets/qrcode`、`GET/POST /assets/{id}/attachments`、`DELETE /assets/attachments/{aid}` | 列表 / 详情 / 增删改；导入导出（`asset:io`）；二维码（`asset:tag`）；附件（≤10MB 白名单） |
| 领用 | `GET /borrows`、`PUT /borrows/{id}/approve`、`PUT /borrows/{id}/reject`、`PUT /borrows/{id}/issue` | 审批与发放（`borrow:approve` / `borrow:issue`） |
| 调拨转移 | `GET/POST /transfers`、`PUT /transfers/{id}/cancel`、`PUT /transfers/{id}/approve`、`PUT /transfers/{id}/reject` | 管理员调拨与员工转移审批（`transfer:manage`）；签收在门户接口 |
| 维修 | `GET /repairs`、`PUT /repairs/{id}/accept`、`PUT /repairs/{id}/finish`、`PUT /repairs/{id}/scrap`、`PUT /repairs/{id}/retry-sync` | 受理 / 完成 / 转报废 / 重试 YiDesk 同步 |
| 归还 | `GET /returns`、`PUT /returns/{id}/accept`、`PUT /returns/{id}/reject` | 归还验收（`return:accept`） |
| 报废 | `GET/POST /scraps`、`PUT /scraps/{id}/approve`、`PUT /scraps/{id}/reject` | 提交（`scrap:manage`）/ 审批（`scrap:approve`） |
| 盘点 | `GET/POST /inventory/tasks`、`GET /inventory/tasks/{id}`、`POST /inventory/tasks/{id}/check`、`POST /inventory/tasks/{id}/complete`、`POST /inventory/tasks/{id}/surplus`、`POST /inventory/tasks/{id}/cancel`、`DELETE /inventory/tasks/{id}`、`PUT /inventory/diffs/{id}/handle`、`GET /inventory/tasks/{id}/diffs`、`POST /inventory/items/{itemId}/photo`、`GET /inventory/tasks/{id}/export` | 建任务 / 核对 / 盘盈 / 差异处理 / 拍照 / 导出（`inventory:manage`） |
| 采购 | `GET/POST /purchases`、`PUT /purchases/{id}/approve`、`PUT /purchases/{id}/reject`、`PUT /purchases/{id}/cancel`、`PUT /purchases/{id}/receive` | 申请 → 审批（`purchase:approve`）→ 到货验收入库 |
| 耗材 | `GET/POST /consumables`、`PUT/DELETE /consumables/{id}`、`POST /consumables/{id}/stock`、`GET /consumables/stats`、`GET /consumables/records` | 台账 / 出入库 / 记录（`consumable:manage`） |
| 看板报表 | `GET /dashboard/stats`、`GET /reports/dept-stats`、`GET /reports/growth-trend`、`GET /reports/depreciation-trend`、`GET /reports/repair-cost`、`GET /reports/idle-assets`、`GET /reports/warranty-expiring`、`GET /reports/dept-stats/export` | `dashboard:view` |
| 员工门户 | `GET /portal/notices`、`GET /portal/assets`、`POST /portal/borrow-applies`、`GET /portal/my-assets`、`GET /portal/pending-confirms`、`PUT /portal/transfer-confirms/{id}`、`GET /portal/my-applications`、`POST /portal/transfer-applies`、`GET /portal/my-approvals`、`PUT /portal/approvals/borrow/{id}`、`PUT /portal/approvals/transfer/{id}`、`POST /portal/repair-applies`、`POST /portal/return-applies`、`GET /portal/consumables`、`POST /portal/consumable-applies`、`GET /portal/my-consumables` | 员工端全部接口（登录即可） |
| 站内消息 | `GET /messages`、`GET /messages/unread-count`、`PUT /messages/read-all`、`PUT /messages/{id}/read` | 站内通知（登录即可） |
| 系统管理 | `/sys/depts`、`/sys/users`（含 `{id}/reset-password`、`users/import-template`、`users/import`、`users/options`）、`/sys/roles`、`/sys/permissions`、`/sys/categories`、`/sys/areas`、`/sys/notices`、`/sys/logs`、`/sys/logs/export`、`/sys/settings`（含 `im-test`、`mail-test`）、`/sys/api-keys`、`/sys/backup/list`、`/sys/backup/download` | 组织 / 用户 / 角色 / 分类 / 区域 / 公告 / 日志 / 设置 / API Key / 备份 |
| 开放接口 | `GET /open/assets/{asset_no}` | 无需 JWT，`X-API-Key` 认证 + `asset:read` 作用域，返回资产财务信息与实时折旧 |

## 测试

```bash
cd backend && python scripts/e2e.py     # 29 组 200 项，0 失败
```

需后端已启动且使用全新数据库（脚本会写入并清理测试数据）。覆盖主题、目录结构与模块逻辑见 [docs/DEV.md](docs/DEV.md)。

## 常见问题

| 现象 | 处理 |
|---|---|
| 启动报 `jwt_secret` 与示例值相同 / 过弱 | 把 `config.example.yaml` 复制为 `config.yaml` 并把 `jwt_secret` 改成 ≥32 位随机字符串，或设置环境变量 `AMS_JWT_SECRET` |
| 启动报缺 `fastapi` / `sqlalchemy` 等模块 | 未安装依赖：`cd backend && python3 -m pip install -r requirements.txt` |
| 端口 3000 被占用 | 改 `config.yaml` 的 `port`（或 `AMS_PORT`）；前端开发代理在 `web/vite.config.js` 中同步修改 |
| 访问 3000 只有 404 / 前端页面不生效 | 先 `cd web && npm run build`，生产模式后端托管 `web/dist` |
| 重置演示数据 | 删除 `backend/data/ams.db*` 后重启后端，自动重建并灌入种子数据（会清空数据） |
| 登录提示「账号已锁定」 | 连续 5 次失败锁定 10 分钟；等待或由系统管理员在「用户管理」重置 |
| 忘记管理员密码 | 不要删库：在 `backend` 目录执行 `python -m app.cli.reset_password`（按提示输入用户名和新口令），或设置 `AMS_RESET_USERNAME` / `AMS_RESET_PASSWORD` 环境变量 |
| 修改密码提示至少 8 位 | 密码策略：≥8 位且同时包含字母和数字 |
| 手机摄像头扫码没反应 | 浏览器要求 HTTPS 或 localhost 环境；扫码枪 / 手动输入不受限 |
| 二维码标签内容 | 二维码内容为资产编号（如 `PC-0042`），用于扫码盘点 |
| 报修后 YiDesk 没收到工单 | 「系统设置 → YiDesk 对接」确认报修推送已开启、地址与 API Key 正确；维修列表「同步失败（可重试）」可手动重试 |
| IM 测试消息发送失败 | Webhook 仅允许公网 http/https；钉钉加签需填加签密钥 |
| 邮件发送失败 | 检查 SMTP 配置并点击测试发送；465 端口启用 SSL |
| 数据在哪 / 如何备份恢复 | 数据库 `backend/data/ams.db`；自动备份在 `backend/data/backups/`（保留 14 份）；恢复 = 停服替换 `ams.db` 后重启 |
| 想换 MySQL | 在 `config.yaml` 设置 `database_url: "mysql+pymysql://user:pass@host:3306/yiasset?charset=utf8mb4"`（已装 `pymysql`），详见 [docs/DEPLOY.md](docs/DEPLOY.md) |
| 资产编号前缀怎么改 | 「资产分类」根分类上配置 2-6 位大写字母前缀；旧编号用 `python -m app.cli.migrate_asset_no` 迁移 |

## 文档索引

| 文档 | 内容 |
|---|---|
| [README.md](README.md) | 本文档：功能总览、快速开始、架构、权限、API、测试与常见问题 |
| [docs/DEPLOY.md](docs/DEPLOY.md) | 部署：生产部署 / systemd / Nginx / 环境变量 / 备份与恢复 / 升级与迁移 / 部署验证清单 |
| [docs/CONFIG.md](docs/CONFIG.md) | 各功能配置与使用：审批流、YiDesk 对接、API Key、IM / 邮件、折旧、盘点、报表、备份 |
| [docs/DEV.md](docs/DEV.md) | 开发指南：目录结构、模块实现逻辑、数据模型、测试覆盖 |
| [docs/AMS-YIDESK-INTEGRATION.md](docs/AMS-YIDESK-INTEGRATION.md) | 与 YiDesk 打通规范：编号规则、API Key、开放接口、报修推送与联调验收 |
| [docs/AMS-FRONTEND-DESIGN.md](docs/AMS-FRONTEND-DESIGN.md) | 前端页面设计规范：设计 Token、弹窗三档、操作列、分页、表单与响应式 |
| [CHANGELOG.md](CHANGELOG.md) | 开发历程、待办计划与批次存档 |
