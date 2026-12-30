# YiAsset 部署手册

> 本文覆盖本机开发、生产部署（systemd / Nginx）、配置与环境变量、数据备份与恢复、升级与迁移（含 SQLite → MySQL）、应急恢复。功能总览见 [README.md](../README.md)，各功能配置见 [CONFIG.md](CONFIG.md)。

## 目录

- [快速开始（本机开发）](#快速开始本机开发)
- [部署手册（生产）](#部署手册生产)
- [配置与环境变量](#配置与环境变量)
- [MySQL 迁移](#mysql-迁移)
- [数据备份与恢复](#数据备份与恢复)
- [升级与迁移](#升级与迁移)
- [应急恢复：忘记管理员密码](#应急恢复忘记管理员密码)
- [安全建议](#安全建议)

## 快速开始（本机开发）

### 环境要求

| 项 | 要求 |
|---|---|
| Python | ≥ 3.10（开发与验证环境 3.12） |
| 依赖 | `backend/requirements.txt`：FastAPI + uvicorn、SQLAlchemy 2.x、PyJWT、bcrypt、APScheduler、httpx、openpyxl、qrcode 等 |
| 数据库 | 默认 SQLite（`backend/data/ams.db`，启动时自动创建）；可选 MySQL 8.x（`database_url` 配置） |
| 端口 | 后端 3000（`config.yaml` 的 `port` 或 `AMS_PORT` 可改），前端开发 5173 |

### 后端

```bash
# 1) 配置：复制示例并改 jwt_secret（与示例值相同会拒绝启动）
cp config.example.yaml config.yaml

# 2) 安装依赖
cd backend
python3 -m pip install -r requirements.txt

# 3) 启动（首次启动自动建库 + 灌入种子数据）
python -m app          # http://localhost:3000，按 config.yaml 的 host / port
```

> 等价写法（项目根目录执行）：`uvicorn app.main:app --host 0.0.0.0 --port 3000 --app-dir backend`
> **必须单 worker**：定时任务（APScheduler）挂在进程内，多 worker 会重复执行提醒 / 备份 / Outbox 重试。

### 前端（开发模式）

```bash
cd web
npm install
npm run dev      # http://localhost:5173，/api 代理到 3000
```

### 前端（生产构建）

```bash
cd web && npm run build      # 产物在 web/dist
cd ../backend && python -m app   # 后端自动托管 web/dist，访问 http://localhost:3000
```

> [!IMPORTANT]
> 仓库不分发前端构建产物；修改前端代码后需重新 `cd web && npm run build`，生产模式才会生效。

### 演示账号

| 账号 | 角色 | 登录端 | 默认密码 |
|---|---|---|---|
| `admin` | 系统管理员 | 后台 `/system` | `123456` |
| `assetmgr` | 资产管理员 | 后台 `/admin` | `123456` |
| `zhangsan` / `lisi` / `wangwu` / `zhaoliu` | 企业员工 | 员工门户 `/portal` | `123456` |

## 部署手册（生产）

### 1. 环境准备

- 安装 Python ≥ 3.10 与 Node.js（仅构建前端时需要）
- 将项目放入部署目录（如 `/opt/yiasset`），至少包含 `backend/`、`web/`、`config.example.yaml`
- 构建前端并安装后端依赖（建议独立虚拟环境）：

```bash
cd /opt/yiasset/web && npm install && npm run build
cd /opt/yiasset/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 准备配置

```bash
cd /opt/yiasset
cp config.example.yaml config.yaml
# 编辑 config.yaml：至少修改 jwt_secret（≥32 字符随机串）与 admin 演示密码（登录后修改）
```

配置项说明见 [配置与环境变量](#配置与环境变量)。`jwt_secret` 与示例值相同或长度不足 32 字符时服务会拒绝启动。

### 3. 启动

```bash
cd /opt/yiasset/backend
.venv/bin/python -m app          # 监听 config.yaml 的 host / port（默认 0.0.0.0:3000）
```

> [!IMPORTANT]
> **单进程运行**：定时任务（提醒 / 自动备份 / Outbox 重试）挂在进程内，SQLite 为单文件数据库，不要用多实例方式同时写同一个库。

#### systemd 常驻（推荐）

```ini
# /etc/systemd/system/yiasset.service
[Unit]
Description=YiAsset 企业资产管理系统
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/yiasset/backend
Environment=AMS_JWT_SECRET=请替换为随机长字符串
ExecStart=/opt/yiasset/backend/.venv/bin/python -m app
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now yiasset
sudo systemctl status yiasset
```

#### Nginx 反向代理（可选）

```nginx
server {
    listen 80;
    server_name asset.example.com;
    client_max_body_size 12m;          # 附件上限 10MB，留出余量

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

### 4. 部署验证清单

| # | 检查项 | 通过标准 |
|---|---|---|
| 1 | 服务启动 | 日志出现 `YiAsset 启动完成` |
| 2 | 首页可访问 | `curl -I http://localhost:3000/` 返回 200（已构建 `web/dist`） |
| 3 | 登录接口 | `POST /api/auth/login` 用 `admin` 登录返回 `code: 0` 与 token |
| 4 | 看板接口 | 带 token 调 `GET /api/dashboard/stats` 返回 `code: 0` |
| 5 | 上传目录可写 | `backend/uploads/` 存在且进程有写权限 |
| 6 | 自动备份 | 启动后 `backend/data/backups/` 出现当日 `ams-backup-*.db` |
| 7 | 端到端回归 | 测试环境用全新数据库运行 `cd backend && python scripts/e2e.py`，29 组 200 项通过 |

## 配置与环境变量

优先级：**环境变量 > `config.yaml` > 代码默认值**。

配置文件查找顺序：`AMS_CONFIG` 环境变量 → 当前目录 `config.yaml` → 仓库根 `config.yaml`；都不存在时回退同目录 `config.example.yaml`（示例密钥会被拒绝启动）。

| 配置项（config.yaml） | 环境变量 | 默认值 | 说明 |
|---|---|---|---|
| `app_name` | — | `YiAsset` | 应用名称（接口文档标题） |
| `host` | `AMS_HOST` | `0.0.0.0` | 监听地址 |
| `port` | `AMS_PORT` | `3000` | 监听端口 |
| `public_base_url` | `AMS_PUBLIC_BASE_URL` | `http://127.0.0.1:3000` | 对外基础地址（预留） |
| `database_url` | `AMS_DATABASE_URL` | 空 | 留空使用 SQLite（`backend/data/ams.db`）；MySQL 见下节 |
| `jwt_secret` | `AMS_JWT_SECRET` | 示例占位 | JWT 签名密钥，**≥32 字符**；与示例值相同或过弱时拒绝启动 |
| `jwt_expire_minutes` | — | `720`（12 小时） | 登录令牌有效期 |
| `backup_keep` | — | `14` | 自动备份保留份数 |
| `upload_max_mb` | — | `10` | 单个上传文件大小上限（MB）：资产附件 / 盘点照片 |
| `cors_origins` | — | 空 | 允许跨域的来源（逗号分隔）；留空表示仅同源访问（前端与后端同源，开发用 Vite 代理） |
| `enable_docs` | — | `false` | 是否开放 `/docs` 与 `/openapi.json`；生产环境建议保持关闭 |
| — | `AMS_CONFIG` | — | 指定 `config.yaml` 路径 |

生成随机密钥：

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

> 业务运行期配置（IM 推送、SMTP、多级审批开关、YiDesk 对接、API Key）在管理台「系统设置」中维护，保存在数据库 `sys_setting` 表，不需要改 `config.yaml`。详见 [CONFIG.md](CONFIG.md)。

## MySQL 迁移

YiAsset 默认 SQLite，改 `database_url` 即可切换 MySQL 8.x（驱动 `pymysql` 已列在 `requirements.txt`）。

### 1. 建库

```sql
CREATE DATABASE yiasset DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. 配置

```yaml
database_url: "mysql+pymysql://user:password@127.0.0.1:3306/yiasset?charset=utf8mb4"
```

### 3. 建表与迁移数据

```bash
cd backend
# 方式 A：以 MySQL 配置启动一次服务，Base.metadata.create_all 自动建 27 张表
python -m app
# 方式 B（推荐）：一条命令完成建表 + 全量复制（先停服，避免 SQLite 写入遗漏）
python -m app.cli.copy_db --target "mysql+pymysql://user:password@127.0.0.1:3306/yiasset?charset=utf8mb4"
```

- `copy_db` 按主键顺序复制全部 27 张表，ID 保持不变；目标库已有数据时加 `--truncate` 先清空
- 附件文件在磁盘上：把 `backend/uploads/`（`attachments/`、`inventory/`）原样拷贝到新部署目录
- 回退：把 `database_url` 改回空（SQLite）重启即可

### 4. 验证

登录 / 台账列表 / 领用审批 / 看板数据抽查；对比源库与目标库的行数（`copy_db` 结束时逐表打印）。

## 数据备份与恢复

### 自动备份

- 服务启动即备份一次，此后每 24 小时一次（APScheduler）
- SQLite：在线备份 API（`sqlite3.Connection.backup`），文件 `backend/data/backups/ams-backup-YYYYMMDD-HHMMSS.db`
- MySQL：调用 `mysqldump`（需系统安装 mysql-client），文件 `backend/data/backups/ams-backup-YYYYMMDD-HHMMSS.sql`
- 保留最近 `backup_keep`（默认 14）份，超出自动清理

### 手动备份与下载

系统管理员在「系统设置 → 数据备份」查看备份列表并下载最新备份；对应接口 `GET /api/sys/backup/list`、`GET /api/sys/backup/download`（需 `setting:manage` 权限）。

### 恢复

1. 停止服务（`sudo systemctl stop yiasset`）
2. 移走现有 `backend/data/ams.db`、`ams.db-wal`、`ams.db-shm`
3. 将备份文件复制为 `backend/data/ams.db`
4. 启动服务，登录验证数据

> MySQL：用 `mysql -u user -p yiasset < ams-backup-YYYYMMDD-HHMMSS.sql` 导入备份库。

### 重置演示数据

删除 `backend/data/ams.db*` 后重启后端，自动重建表结构并灌入种子数据（**会清空现有数据**，生产环境请先备份）。

## 升级与迁移

### 升级步骤

```bash
sudo systemctl stop yiasset
# 更新代码后：
cd /opt/yiasset/web && npm install && npm run build
cd /opt/yiasset/backend && .venv/bin/pip install -r requirements.txt
sudo systemctl start yiasset
```

- 启动时 `init_schema()` 自动建缺失表、`ensure_columns()` 自动补齐旧库新增列（幂等），无需手工执行 SQL
- `backend/uploads/`（`attachments/`、`inventory/`）启动时自动创建，升级时保留
- 升级前建议在「系统设置 → 数据备份」下载一份备份

### 资产编号迁移（旧编号 → `前缀-序号`）

存量旧编号（如 `01010001`）可用一次性脚本转换（在 `backend` 目录执行）：

```bash
python -m app.cli.migrate_asset_no --dry-run   # 只打印新旧对照表，不写库
python -m app.cli.migrate_asset_no             # 执行迁移（先自动备份）
```

- 执行前自动备份到 `backend/data/ams-backup-pre-rename-<时间戳>.db`
- 输出新旧对照表 `backend/data/migration-asset-no-<时间戳>.csv`，供 YiDesk 对齐 `asset_tag`
- 已是新格式的编号自动跳过；目标编号冲突时脚本会中止

## 应急恢复：忘记管理员密码

1. **优先**：用另一名系统管理员账号登录，在「用户管理」重置密码
2. **无其他管理员**：停服后在 `backend` 目录执行（口令不回显、不进命令参数）：

```bash
cd backend
python -m app.cli.reset_password
# 按提示输入用户名与新口令；无交互环境可用环境变量（用完即弃）：
# AMS_RESET_USERNAME=admin AMS_RESET_PASSWORD='NewPass123' python -m app.cli.reset_password
```

> 新密码需满足策略：≥8 位且同时包含字母和数字。同时会清除登录失败锁定状态。

3. **兜底**：从 `backend/data/backups/` 取最近备份按「数据备份与恢复」步骤恢复

## 安全建议

- 修改所有演示账号的默认密码（`123456`），或停用不需要的演示账号
- 设置高强度 `jwt_secret`（≥32 字符），并妥善保管
- 生产环境通过 Nginx 暴露 443（HTTPS）并启用访问控制；手机摄像头扫码要求 HTTPS 或 localhost
- 仅向可信网络开放 3000 端口；`/uploads` 需登录且具备 `asset:view` / `inventory:manage` 权限才能访问，仍建议通过 Nginx / 防火墙限制来源
- 定期检查「操作日志」，关注登录失败记录（含 IP 与原因）
- 备份文件包含完整业务数据，下载与存放时注意权限
