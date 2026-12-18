# Intersection IPAM —— 智慧交通路口 IP 地址规划与运维管理平台

一期 900 个路口，单路口 60+ 设备，模块化单体 + PostgreSQL + React + Android。

当前进度：**B8 变更审批**（B3 已完成 Keycloak 统一认证与 RBAC；B4 提供 Web 管理端与业务查询；B5 提供 Excel 模板、预校验与原子导入；B6 提供设备 IP 运维、保留地址、审计与系统设置；B7 提供 Kotlin Compose 只读查询端；B8 提供变更审批双人复核与实施闭环）。

## 端口约定（本机已占用 80/443/8081/5432，故统一重映射）

| 用途 | 端口 |
|---|---|
| FastAPI（开发直连） | 8000 |
| Web 开发服务（Vite） | 5173 |
| PostgreSQL（容器映射） | 55433 |
| Keycloak | 8082（本机 8082 被 nginx 占用时改用 18082，通过 `KEYCLOAK_PORT` 与 `KEYCLOAK_BASE_URL` 同步调整） |
| Nginx 统一入口（生产形态） | 8090 |

## 环境要求

- Arch Linux WSL2，Docker 29+（含 compose 插件）
- uv（管理 Python 3.13 与虚拟环境）
- Node 22+ 与 pnpm（B4 起使用）

## 包源说明（本机实测）

`pypi.org` 与 Docker Hub 直连不可用，因此：

- Python 依赖走阿里云镜像，已固化在 `backend/pyproject.toml` 的 `[[tool.uv.index]]`；
- Docker 镜像走本机已配置的 registry 镜像；
- 前端依赖（B4 起）使用 `https://registry.npmmirror.com`。

## 快速开始

```bash
cp .env.example .env          # 首次执行
make install                  # 创建 backend/.venv 并安装依赖
make dev-up                   # 启动开发依赖：PostgreSQL（55433）与 Keycloak（8082）
make migrate                  # Alembic 升级到最新版本
make seed                     # 写入基础字典数据（幂等）
make api                      # 启动 API：http://127.0.0.1:8000
make web-install              # 安装 Web 管理端依赖（pnpm）
make web                      # 启动 Web 管理端：http://127.0.0.1:5173
```

自检：

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/health/ready     # 校验数据库连通
```

## 认证与开发账号（B3）

Keycloak 启动时自动导入 `intersection-ipam` 域（`deploy/keycloak/realm-export.json`）：

- 管理控制台：http://127.0.0.1:8082 （默认；本机改用 18082，见 `KEYCLOAK_PORT`；账号 `KEYCLOAK_ADMIN` / `KEYCLOAK_ADMIN_PASSWORD`）
- 客户端：`ipam-web`（Web，PKCE）、`ipam-android`（App，PKCE），访问令牌 audience 为 `ipam-api`
- 开发用户（仅开发域，密码均为 `Ipam@12345`）：

| 用户 | 角色 | 说明 |
|---|---|---|
| `admin` | SUPER_ADMIN | 全部功能 |
| `sysadmin` | SYSTEM_ADMIN | 业务配置 |
| `planner` | PLANNER | 路口规划、IP/VLAN 分配、Sub 扩容 |
| `ops` | OPS | 查询、设备 IP 维护、网络实施确认 |
| `approver` | APPROVER | 变更审批 |
| `viewer` | VIEWER | 只读查询 |

获取令牌并调用 API（密码模式仅用于本机联调）：

```bash
make token u=planner            # 输出 Keycloak token JSON
TOKEN=$(make token u=planner | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/v1/auth/me
```

`AUTH_ENABLED=false` 只允许在 local/test/dev 环境使用；其他环境启动即报错。

## Web 管理端（B4）

前端为 Vite + React + TypeScript，使用 Keycloak `ipam-web` 客户端以 OIDC PKCE 登录，通过 `/api` 代理访问后端。

- 打开 http://127.0.0.1:5173 ，点击「使用统一认证登录」，开发账号如 `planner` / `Ipam@12345`
- 页面：平台概览、路口管理（含网络、地址段与设备）、自动规划（预览与提交）、Sub 扩容与网络实施确认、地址池、VLAN、地址段、设备、批量导入、变更审批、全局搜索
- 前端环境变量见 `frontend/.env.example`；`VITE_KEYCLOAK_URL` 需与根 `.env` 的 `KEYCLOAK_BASE_URL` 保持一致（本机为 `18082`）
- 仅本地调试可同时关闭前后端认证（`VITE_AUTH_ENABLED=false` 且 `AUTH_ENABLED=false`）；默认保持 `true`
- Vite 将 `/api` 代理到 `http://127.0.0.1:8000`，开发时无需额外配置跨域

## Excel 批量导入（B5）

入口：Web 管理端「运营 → 批量导入」，接口位于 `/api/v1/imports`。

- 模板下载：`GET /imports/template`，含「路口」「设备」两个数据 Sheet 与「填写说明」示例，请勿修改表头
- 上传预校验：`POST /imports`（multipart：`file` + `mode`），仅解析与校验，不写业务数据；校验结果、错误明细与任务状态（`READY` / `FAILED`）随任务落库
- 导入模式：`CREATE` 仅新增、`UPDATE` 仅更新、`INCREMENTAL` 存在则更新否则新增
- 错误报告：`GET /imports/{id}/error-report` 下载带 BOM 的 CSV，可直接用 Excel 打开
- 原子提交：`POST /imports/{id}/commit`，仅 `READY` 任务可提交；全部行在同一事务内写入，任一行失败整体回滚并标记 `ROLLED_BACK`，同时写入 `IMPORT` 审计
- 行数上限由系统参数 `import.max_rows` 控制（默认 20000），单文件不超过 10MB
- 写操作需要 `SUPER_ADMIN` / `SYSTEM_ADMIN` / `PLANNER` 角色，查看与模板下载对已登录用户开放

## 变更审批（B8）

入口：Web 管理端「运营 → 变更审批」，接口位于 `/api/v1/change-requests`。

- 变更类型：`IP_CHANGE`（设备换址）、`SUB_EXPANSION`（Sub 扩容）、`VLAN_ADJUST`（VLAN 调整）、`DEVICE_OFFLINE`（设备下线）
- 状态机：`DRAFT → PENDING → APPROVED / REJECTED → IMPLEMENTED`；`DRAFT` / `PENDING` 可取消为 `CANCELLED`
- 双人复核：申请人不能审批自己提交的单据；创建、提交、审批、驳回、取消、实施均写入 `change_request` 审计
- 实施前置：仅 `APPROVED` 可实施。IP 变更复用设备 IP 绑定服务（已有生效绑定时自动换址并保留历史）；Sub 扩容复用扩容服务，生成 `PENDING_NETWORK` 补充地址段；VLAN 调整由网络实施方线下执行后回填实施说明；设备下线自动将设备状态置为 `OFFLINE`
- 角色：发起与撤销需 `SUPER_ADMIN` / `SYSTEM_ADMIN` / `PLANNER` / `OPS`；审批需 `SUPER_ADMIN` / `APPROVER`；实施需 `SUPER_ADMIN` / `SYSTEM_ADMIN` / `OPS`
- 页面提供「我的申请 / 待我审批 / 全部单据」三个视图，支持按状态与类型筛选，详情展示变更前后值与审批、实施记录

## Android 查询端（B7）

入口：`android/`，Kotlin + Jetpack Compose；仅提供只读查询，写操作仍在 Web 端完成。

- 登录：Keycloak OIDC 授权码 + PKCE（client `ipam-android`，回调 `com.tj.ipam://oauth2redirect`），令牌本地加密私有存储并按需刷新
- 页面：总览（路口/设备/地址段/VLAN 统计、地址池使用率、最近地址段）、路口（详情含网络、地址段与设备）、地址段（详情含容量、保留地址、设备绑定）、设备（详情含 IP 绑定历史）、全局搜索（路口/CIDR/设备/IP）
- 查询接口复用 `/api/v1`，未新增后端接口
- 构建：需要 JDK 17 与 Android SDK 35；`make android-build` 生成 `app/build/outputs/apk/debug/app-debug.apk`，`make android-test` 运行单元测试
- SDK 路径：设置 `ANDROID_HOME`，或写入 `android/local.properties`（`sdk.dir=...`，已 gitignore）
- 联调地址：模拟器默认 API `http://10.0.2.2:8000/api/v1/`、认证 `http://10.0.2.2:18082/realms/intersection-ipam`；可用 `-Pipam.apiBaseUrl=... -Pipam.oidcIssuer=...` 覆盖。Debug 允许明文 HTTP，仅限本地联调
- Gradle Wrapper 分布地址使用腾讯镜像（与 pypi/npm 镜像策略一致），仓库依赖仍为 google()/mavenCentral()

## 常用命令

| 命令 | 说明 |
|---|---|
| `make dev-up` / `make dev-down` | 启停开发依赖容器（数据库 + Keycloak） |
| `make auth-logs` | 查看 Keycloak 日志 |
| `make token u=NAME` | 获取开发用户访问令牌 |
| `make migrate` / `make migrate-down` | Alembic 升级 / 回退到 base |
| `make revision m="msg"` | 生成迁移脚本 |
| `make api` | 本地启动 API（热重载） |
| `make web-install` / `make web` / `make web-build` | 安装依赖 / 启动 Web / 构建 Web |
| `make android-build` / `make android-test` | 构建 Android Debug APK / 运行 Android 单元测试 |
| `make test` | 运行后端测试 |
| `make lint` | ruff 静态检查 |
| `make fmt` | ruff 格式化 |

## 目录结构

```
backend/     FastAPI 应用、迁移、测试
database/    DDL 参考、种子数据、初始化脚本
deploy/      docker-compose、nginx、keycloak、pgbackrest
frontend/    React 管理端（B4 概览/路口/规划/扩容，B5 批量导入，B6 运维与系统设置，B8 变更审批）
android/     Kotlin Compose 查询端（B7 总览/路口/地址段/设备/搜索）
templates/   Excel 模板（B5 起，导入模板由接口按需生成）
docs/        架构、数据库、API、部署、验收文档
```

## 交付边界

本仓库为逐批交付的在建工程。规划记录默认进入 `PLANNED`，必须由网络实施方确认（SVI 第二地址、路由、ACL、DHCP、ARP）后才允许转 `ACTIVE`；生产上线前需完成真实地址池审核、备份恢复演练与企业 IdP 联调。
