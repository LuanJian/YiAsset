# YiAsset × YiDesk 打通规范

> 适用对象：**YiAsset（企业资产管理系统，`YiAsset/`，内部简称 AMS）的改进实施方**
> 对端系统：YiDesk（IT 运维工单台，`itops-helpdesk/`）
> 配套文档：[AMS-FRONTEND-DESIGN.md](./AMS-FRONTEND-DESIGN.md)（前端页面设计规范）
> 版本：v1.0 · 2026-12-27

---

## 0. 一句话结论

两套系统**保持独立部署、独立数据库、独立业务边界**，只通过三个契约连接：

| 契约 | 方向 | 机制 |
|---|---|---|
| ① 资产编号编码规则 | 双向（约定） | 纯约定，无接口 |
| ② 维修单 → 工单 | AMS → YiDesk | YiDesk 开放 API（`X-API-Key`） |
| ③ 资产财务信息 → 工单 | YiDesk ← AMS | AMS 开放只读 API（新增，`X-API-Key`） |
| ④ 单点登录 | 双向（可选） | 共享 `sub` 语义的 JWT 互认，**不是**共享 secret |

**不做的事**：不合并数据库、不共享用户表、不让 YiDesk 反向写 AMS、不把折旧/采购/领用搬进 YiDesk。

---

## 1. 职责边界（必须写进两边文档）

同一台物理设备会在两套系统各有一条记录，**不重复录入业务数据，各管一段**。

| 维度 | AMS 权威 | YiDesk 权威 |
|---|---|---|
| 资产编号 | ✅ 主数据源 | 引用方（字段名 `asset_tag`） |
| 原值 / 采购日期 / 供应商 | ✅ | ❌ 不存 |
| 折旧（月折旧/累计/净值） | ✅ 实时计算 | ❌ 通过接口读 |
| 部门 / 存放区域 | ✅ `dept_id` / `area_id` | ❌ 只有 `location` 文本 |
| 领用 / 借用 / 转移 / 归还审批 | ✅ | ❌ |
| 采购 / 报废审批 / 盘点差异 | ✅ | ❌（YiDesk 报废审批只管 IT 设备生命周期留痕） |
| 品牌 / 型号 / SN | ✅ | ✅（两侧都可有，冲突时以 AMS 为准） |
| 计算机名 / 域账号 / 系统 / 内存 / MAC | ❌ | ✅ |
| IP / 在线状态 / 探活 | ❌ | ✅ |
| 机柜 U 位 | ❌ | ✅ |
| 合规巡检 / 软件许可 | ❌ | ✅ |
| **维修工单流程（SLA/催办/满意度）** | 发起方 | ✅ 承接方 |

**核心原则**：AMS 管"东西值多少钱、归谁、走了什么审批"；YiDesk 管"东西能不能用、坏了怎么修"。

---

## 2. 契约一：资产编号编码规则

### 2.1 目标

`AMS.asset.asset_no` 与 `YiDesk.assets.asset_tag` 使用**同一套编码**，使其成为唯一可靠的跨系统关联键。

### 2.2 编码格式

```
<分类前缀>-<4位序号>
```

| 段 | 规则 | 示例 |
|---|---|---|
| 分类前缀 | 大写字面，2–6 位，见下表 | `PC` |
| 分隔符 | 单个连字符 `-` | `-` |
| 序号 | 4 位十进制，同前缀内从 `0001` 递增，超过 9999 时扩到 5 位 | `0042` |

完整示例：`PC-0042`、`PRN-0007`、`NET-0135`、`MON-0012`

正则（用于两侧校验，必须一致）：

```
^[A-Z]{2,6}-\d{4,5}$
```

### 2.3 分类前缀表（两侧共用，不可自行扩展）

| 前缀 | 设备类别 | YiDesk 对应 `category` |
|---|---|---|
| `PC` | 台式机 / 笔记本 / 一体机 | `电脑` |
| `MON` | 显示器 | `显示器` |
| `PRN` | 打印机 / 复印机 / 扫描仪 | `打印机` |
| `NET` | 交换机 / 路由器 / 防火墙 / AP | `网络设备` |
| `PER` | 键鼠 / 摄像头 / 耳机 / 移动硬盘等外设 | `外设` |
| `SRV` | 服务器 / 存储 | `网络设备` |
| `UPS` | UPS / 电池包 | `网络设备` |
| `OTH` | 其他 | `其他` |

新增前缀必须**先改本规范并同步到 YiDesk**，不得单方扩展。

### 2.4 编号分配责任

- **分配权归 AMS**：新资产入库（含采购验收入库）时由 AMS 生成编号。
- **YiDesk 不自行编号**：YiDesk 侧登记资产时 `asset_tag` 必须由用户从 AMS 抄录，或留空等 AMS 回填。
  - 现状：YiDesk 终端资产留空会自动生成 `PC-YYYYMM-NNNN`，网络设备生成 `NET-0001`。**这两套自动生成逻辑在打通后应视为「临时编号」**，需在 AMS 侧建立编号后人工对齐一次。
  - 对齐完成后，YiDesk 应关闭自动生成（见 §6 改造清单 T3）。

### 2.5 唯一性

- `asset_no` / `asset_tag` 在各自系统内**必须唯一**（两边已是唯一索引，保持）。
- 不做跨系统唯一约束（无共享库），靠"AMS 分配 + YiDesk 抄录"保证一致。

---

## 3. 契约二：AMS 维修单 → YiDesk 工单

### 3.1 场景

AMS 的维修工单（`repair_order`）是"资产坏了要修"的简化记录，没有 SLA、没有催办、没有满意度。IT 实际处置时希望走 YiDesk 的工单流程。

### 3.2 方案：AMS 主动推送，YiDesk 承接

```
员工在 AMS 报修
   ↓  AMS 创建 repair_order（status=pending，作为本地留痕）
   ↓  AMS 调 YiDesk 开放 API 建单（失败不阻塞本地流程）
YiDesk 生成工单（channel=ams，asset_id 尽量关联）
   ↓  SLA 计时 / 智能分派 / IM 通知 / 催办 / 满意度 全部由 YiDesk 负责
YiDesk 工单状态变化
   ↓  YiDesk 出站 Webhook 回调 AMS（可选，见 §3.6）
AMS 更新 repair_order.status
```

**关键原则：AMS 侧流程不被 YiDesk 阻塞**。YiDesk 不可用时，AMS 照常创建本地维修单，工单推送进重试队列。

### 3.3 YiDesk 侧前置准备（AMS 需知晓）

AMS 需要在 YiDesk 管理台完成两件事：

1. **创建 API Key**：系统设置 → 开放平台 → API Key → 新建，勾选「允许建单」权限（见 §5.1）。明文只在创建时返回一次。
2. **登记来源渠道**：告知 YiDesk 运维侧 `channel` 取值 `ams`，用于工单列表筛选与统计区分。

### 3.4 接口：创建工单

```http
POST /api/open/tickets
Content-Type: application/json
X-API-Key: <AMS 持有的 YiDesk API Key>
```

请求体：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `title` | string | ✅ | 2–200 字。建议 `"{设备名} 报修：{故障摘要}"`，长度超限由 AMS 截断 |
| `description` | string | | 故障详细描述，≤8000 字 |
| `category` | string | | 见 §3.5 映射表；不传默认「其他」 |
| `priority` | string | | `low` / `medium` / `high` / `urgent`，默认 `medium` |
| `asset_tag` | string | ✅ | **AMS 资产编号**，YiDesk 据此反查本地资产并关联 `asset_id`；查不到则留空关联但仍建单 |
| `requester_name` | string | | 报修人姓名，用于工单显示；不传则显示 API Key 名称 |
| `requester_email` | string | | 报修人邮箱，用于满意度评价回传（可选） |
| `external_ref` | string | ✅ | **AMS 维修单号**（如 `WX20261227001`），用于幂等与回调匹配 |
| `custom_fields` | object | | 透传，建议放 `{"ams_repair_no": "...", "fault_desc": "..."}` |

幂等规则：**同一 `external_ref` 重复提交，YiDesk 返回已存在的工单（HTTP 200），不重复建单**。

响应（HTTP 201 / 200）：

```json
{
  "ticket_id": 1234,
  "no": "IT202612270001",
  "status": "pending",
  "url": "http://<yidesk-host>/tickets/1234"
}
```

### 3.5 分类映射（AMS → YiDesk `category`）

YiDesk 工单分类固定白名单，AMS 需按下表映射，**映射不到的归「其他」**：

| AMS 故障类型 | YiDesk category |
|---|---|
| 硬件故障（主板/硬盘/内存/电源） | `硬件维修` |
| 屏幕/显示器故障 | `硬件维修` |
| 打印机卡纸/缺粉/驱动 | `打印设备` |
| 网络不通/掉线/IP 冲突 | `网络问题` |
| 账号/权限/密码 | `账户相关` |
| 系统崩溃/蓝屏/重装 | `系统安全` |
| 软件安装/授权 | `软件安装` |
| 会议室设备（投屏/麦克） | `会议设备` |
| 其他 | `其他` |

### 3.6 回调：YiDesk → AMS（可选，第二阶段）

YiDesk 出站 Webhook 仅支持 `https`，且**拒绝私网地址**（SSRF 防护）。因此：

- **若 AMS 与 YiDesk 同在内网**：无法直接接收 YiDesk 的 Webhook。
- **推荐替代方案**：AMS 定时轮询 YiDesk 开放接口 `GET /api/open/tickets?external_ref=...`（需在 YiDesk 侧扩展该查询参数，见 §6 改造清单 Y2），或用 AMS 侧定时任务按 `external_ref` 拉状态。

Webhook 事件（若将来有公网出口）：`ticket.created` / `ticket.updated` / `ticket.resolved` / `ticket.closed`，签名算法 HMAC-SHA256，密钥在 YiDesk 侧配置。

---

## 4. 契约三：AMS 资产财务信息 → YiDesk 工单详情

### 4.1 场景

IT 工程师在 YiDesk 处理工单时，希望看到这台设备的**原值、折旧、采购日期、保修到期**，以判断"值不值得修"。这些数据只在 AMS。

### 4.2 方案：AMS 新增只读开放 API

AMS 需新增一个仅供服务间调用的只读接口。

```http
GET /api/open/assets/{asset_no}
X-API-Key: <YiDesk 持有的 AMS API Key>
```

响应（HTTP 200）：

```json
{
  "asset_no": "PC-0042",
  "name": "启天M450",
  "category_name": "笔记本电脑",
  "brand": "Lenovo",
  "model_spec": "启天M450",
  "sn": "PF2X9K3L",
  "status": "in_use",
  "status_label": "在用",
  "purchase_date": "2024-06-15",
  "price": 4800.00,
  "supplier": "联想代理商",
  "warranty_until": "2027-06-14",
  "dept_name": "综合管理部",
  "area_name": "A栋3F办公区",
  "owner_name": "张明",
  "depreciation": {
    "monthly": 76.00,
    "months": 18,
    "total_depreciable": 4560.00,
    "accumulated": 1368.00,
    "net_value": 3432.00
  }
}
```

`depreciation` 字段口径直接复用 `backend/app/services/depreciation.py` 的 `calc_depreciation()` 返回值，**不得另算**。

资产不存在时返回 `404` + `{"error": "资产不存在"}`。

### 4.3 API Key 设计（AMS 需新增）

AMS 目前只有「用户 JWT」，没有服务间凭据。需要新增：

| 项 | 要求 |
|---|---|
| 表 | `api_key(id, name, key_hash, scopes, enabled, created_at, last_used_at)` |
| 存储 | 只存 `SHA-256(key)` 十六进制，**明文只在创建时返回一次** |
| 生成 | `key = "ams_" + 32 字节随机 hex`（`crypto.randomBytes(32)`） |
| 校验 | 收到请求时对 header 值做 SHA-256，查表比对，`enabled=1` 才通过 |
| 作用域 | `scopes` 逗号分隔，本规范只用到 `asset:read`；后续可扩展 `repair:read` |
| 权限 | 创建/删除/查看列表需 `setting:manage`；**不得**用用户密码或 JWT 代替 |
| 传输 | 仅允许内网调用；若跨网段必须 HTTPS |

**不得写入源码或测试**：密钥值只能来自环境变量（`AMS_API_KEY` 由运维注入数据库）或管理界面创建，测试中用环境变量 `TEST_AMS_API_KEY`，缺失则跳过该用例。

### 4.4 YiDesk 侧消费方式

- 工单详情页展示资产时，若本地 `assets` 表无财务字段，则按 `asset_tag` 调用 AMS 接口取数，**只读缓存 5 分钟**，AMS 不可用时降级为"财务信息暂不可用"，不阻塞工单处理。
- 反向：YiDesk **不把**这些字段写回本地库（避免双写不一致）。

---

## 5. 契约四：单点登录（可选，第三阶段）

### 5.1 现状与限制（重要）

两边 JWT **不能直接互认**，原因：

| 项 | AMS | YiDesk |
|---|---|---|
| 签名密钥 | 配置项 `jwt_secret`（`config.yaml`，可用 `AMS_JWT_SECRET` 覆盖） | 配置项 `jwt_secret`（`config.yaml`） |
| 载荷 | `{id, iat, exp, jti}` | `{sub, role, pwd_epoch, iat, exp, jti}` |
| 有效期 | 12h | 配置项 `jwt_expire_minutes` |
| 算法 | HS256 | HS256 |
| 用户主键 | `sys_user.id` | `users.id` |

**结论：无法直接互认。** 三个可选路径：

### 5.2 方案 A：共享密钥 + 统一 claims（推荐，成本最低）

前提：两系统可共享一个环境变量（同一台机器或同一套密钥管理）。

1. 约定共享 `SSO_SECRET`（HS256），由运维注入，**不进代码库**。
2. 统一 claims：

```json
{
  "sub": "<全局用户标识>",
  "iss": "ams" | "yidesk",
  "role": "admin|engineer|employee|asset_admin",
  "name": "张明",
  "email": "zhangming@corp.com",
  "iat": 1735200000,
  "exp": 1735243200
}
```

3. `sub` 取**员工工号**（两边用户表都有 `employee_no` / 可加字段），而非各自的自增 id。
4. 各自校验：验签通过后，用 `sub` 查本系统用户表；查不到则拒绝（**不做自动注册**）。
5. AMS 需新增：登录后签发统一 claims 的 token；`backend/app/core/deps.py` 的 `get_current_user` 兼容读 `sub`。

风险：任一侧密钥泄露 = 两侧同时失守。必须限制 `SSO_SECRET` 的注入范围。

### 5.3 方案 B：OIDC 中央认证（推荐，长期）

部署一个轻量 OIDC Provider（Keycloak / Authentik），两边都作为 RP。适合以后要接更多系统时使用。

### 5.4 方案 C：跳转换票（成本最低，安全性中等）

AMS 登录页加「用 YiDesk 账号登录」按钮 → 跳 YiDesk 授权页 → YiDesk 回调 AMS 携带一次性 ticket → AMS 用 ticket 向 YiDesk 换取用户信息。需要双方各加一个接口。

**建议顺序**：先不做 SSO（各自登录完全可用），等两系统都被日常使用后再上方案 A。

---

## 6. AMS 改造清单（本次要做的）

按优先级排列，P0 必须做，P1 建议做，P2 视情况。

### P0-1 资产编号编码改造

| 项 | 现状 | 目标 |
|---|---|---|
| `genAssetNo()` | `分类编码 + 4 位流水`（如 `01010001`） | 改为 §2.2 的 `前缀-序号`（如 `PC-0042`） |
| 存量数据 | 已有 31 台资产是旧格式 | 写一次性迁移脚本：按 `category_id` 映射前缀，重排序号，**同步输出新旧对照表 CSV 供 YiDesk 对齐** |
| 校验 | 无格式校验 | 新增/编辑时校验 `^[A-Z]{2,6}-\d{4,5}$`，不符报错 |

迁移脚本必须**先备份**（SQLite 在线备份 API / `mysqldump`），且提供 `--dry-run` 打印对照表。已实现为 `backend/app/cli/migrate_asset_no.py`。

### P0-2 新增服务间 API Key

见 §4.3。落地内容：
- `backend/app/models/integration.py` 新增 `api_key` 表（启动时 `init_schema()` 自动建表 / `ensure_columns()` 补列）
- `backend/app/core/deps.py`：`api_key` 校验 `X-API-Key` 并注入 scope，`require_scope` 校验作用域
- `backend/app/api/sys.py` 新增 `GET/POST/DELETE /api/sys/api-keys`（`setting:manage`）
- `Settings.vue` 新增「API Key」区块（列表 + 新建 + 停用/删除，明文只显示一次）

### P0-3 新增开放只读接口

`GET /api/open/assets/{asset_no}`，见 §4.2。放在 `backend/app/api/open.py`，路由不依赖 `get_current_user`，只过 `api_key` / `require_scope` 校验。

### P1-1 维修单推送 YiDesk

- `backend/app/api/repairs.py` 的报修入口按「同步到 YiDesk」开关（`sys_setting.ams_push_to_yidesk`）决定是否推送
- 新增 `backend/app/services/yidesk.py`：`create_ticket_remote()`，读 `sys_setting.yidesk_base_url` + `yidesk_api_key`
- 失败进本地重试表 `outbox(id, kind, payload, attempts, next_retry_at, last_error)`，每 60 秒重试，最多 5 次
- **不阻塞**：报修成功后异步推送，推送状态在维修单详情显示「已同步 / 同步失败（可重试）」

### P1-2 详情页展示 YiDesk 工单链接

维修单详情增加「IT 工单」字段，存 `ticket_id` 与 `url`，可点击跳转。

### P2-1 SSO（方案 A）

见 §5.2。前提是两系统共用 `SSO_SECRET`。

### P2-2 反向回调

见 §3.6，需公网出口或改为轮询。

---

## 7. YiDesk 侧配套改造清单（供参考，非 AMS 负责）

| 编号 | 内容 | 状态 |
|---|---|---|
| Y1 | 开放接口新增 `POST /api/open/tickets`（建单，`X-API-Key`） | 待做 |
| Y2 | `GET /api/open/tickets` 增加 `external_ref` 查询参数 | 待做 |
| Y3 | 关闭 `PC-YYYYMM-NNNN` / `NET-0001` 自动编号，改由 AMS 抄录 | 待做 |
| Y4 | `Ticket` 增加 `channel=ams` 与 `external_ref` 字段 | 待做 |
| Y5 | 工单详情按 `asset_tag` 调 AMS 取财务信息（5 分钟缓存 + 降级） | 待做 |
| Y6 | 报废审批（已有，本次已完成，与本规范无关） | ✅ 已完成 |

---

## 8. 联调验收标准

| # | 验收项 | 通过标准 |
|---|---|---|
| 1 | 编号规则 | AMS 新建资产生成的编号匹配 `^[A-Z]{2,6}-\d{4,5}$`；YiDesk 按该编号能查到对应资产 |
| 2 | 存量迁移 | 31 台旧资产全部迁移，对照表 CSV 条数一致、无重号、无丢失 |
| 3 | API Key | 明文只在创建时返回；停用后调用返回 401；DB 中无明文 |
| 4 | 开放接口 | `GET /api/open/assets/PC-0042` 返回折旧字段，数值与 AMS 资产详情页一致 |
| 5 | 维修推送 | AMS 报修 → YiDesk 出现工单（`channel=ams`）→ `external_ref` 与维修单号一致 |
| 6 | 幂等 | 同一 `external_ref` 重复推送，YiDesk 只有 1 张工单 |
| 7 | 降级 | 停掉 YiDesk，AMS 报修仍成功，推送进重试队列并显示「同步失败」 |
| 8 | 安全 | 不带 Key 调用开放接口返回 401；Key 在日志中不得出现明文 |

---

## 9. 明确不做的事

| 不做 | 原因 |
|---|---|
| 合并数据库 | 分属两个系统（AMS 资产域 vs YiDesk IT 运维域），表结构无交集；两者后端技术栈已统一为 Python + SQLAlchemy |
| 共享用户表 | 权限模型不同（AMS 26 个细粒度权限点 vs YiDesk 9 个扁平权限点） |
| YiDesk 反向写 AMS | 会造成双主数据源，冲突无法仲裁 |
| 把折旧/采购/领用搬进 YiDesk | 属财务域，会让运维台重心跑偏 |
| 把机柜 U 位/探活搬进 AMS | 属运维域，AMS 无网络拓扑概念 |
| 自动注册跨系统用户 | 用户主数据应只有一处权威（建议 HR 系统或 AMS） |

---

## 附录 A：术语对照

| AMS 术语 | YiDesk 术语 | 说明 |
|---|---|---|
| `asset` / 资产 | `assets` / 资产（终端设备） | 同一物理设备的两条记录 |
| `asset_no` | `asset_tag` | 关联键，格式见 §2.2 |
| `repair_order` / 维修单 | `tickets` / 工单 | AMS 发起，YiDesk 承接 |
| `sys_user` | `users` | 不共享，靠 `sub`（工号）对齐 |
| `in_stock` | `闲置` | 状态语义接近但不等价，**不做状态同步** |
| `scrapped` | `报废` | 同上 |

## 附录 B：状态不映射说明

两系统状态机**不做同步**，各自维护：

- AMS 6 态：`in_stock / in_use / repair / return_pending / scrap_pending / scrapped`
- YiDesk 4 态：`在用 / 维修中 / 闲置 / 报废`

唯一例外：AMS 维修单状态变化时，可选择性通知 YiDesk 更新工单备注（不改变工单状态机）。
