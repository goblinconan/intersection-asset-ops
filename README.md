# IAOMP —— 路口综合资产管理与运维平台

以 900 个交通路口为一期规划规模，统一管理网络设备、服务器与工控机、交通信号控制设备、摄像机与视频设备、雷达与检测设备及其他 IoT 设备的资产主数据、网络资源、拓扑、监控、配置、工单、巡检、自动化与移动运维。

本仓库由既有 IPAM 工程升级而来（保留提交历史），当前处于 **P7：旧数据迁移、生产化部署、备份恢复演练与验收**，版本 **1.0.0**。

## 当前进度

| 批次 | 内容 | 状态 |
|---|---|---|
| P0 | 基线审计、新仓库/新数据库/新 realm/新端口、工程骨架与 CI 质量门禁 | 已完成 |
| P1 | `asset`/`org`/`site` 资产主数据模块、asset_id 主数据、Ant Design 前端骨架 | 已完成 |
| P2 | `ipam`/`topology` 网络资源迁移与拓扑 | 已完成 |
| P3 | `monitoring`/`itsm` 监控告警与工单运维（config/inspection 列入后续批次） | 已完成 |
| P4 | `automation`/`inventory` 自动化执行审批与备件库存 | 已完成 |
| P5 | `ai` 规则引擎辅助建议与 GIS/运行大屏 | 已完成 |
| P6 | 移动端扩展为现场巡检与工单处理 | 已完成 |
| P7 | 旧数据迁移、生产化部署、备份恢复演练与验收 | 已完成（本批） |

旧 IPAM 能力（路口、地址池、VLAN、地址段、设备、批量导入、变更审批、Android 查询）在 P1–P5 期间保持可用，随新模块逐步迁移。

## 技术基线

| 领域 | 选型 |
|---|---|
| 后端 | FastAPI + SQLAlchemy 2.x + Alembic（Python 3.13） |
| 数据库 | PostgreSQL 17 + PostGIS 3.5（开发镜像 `postgis/postgis:17-3.5`） |
| 缓存/消息 | Redis、RabbitMQ（P3/P4 启用） |
| 文件存储 | MinIO / S3 兼容接口（P4 启用） |
| 身份 | Keycloak 26.1（realm `intersection-asset-ops`） |
| Web | React 19 + TypeScript + Vite（P1 起引入 Ant Design） |
| 移动端 | Kotlin + Jetpack Compose |
| GIS/拓扑 | MapLibre GL JS、Cytoscape.js（P1 起） |
| 部署 | Docker Compose + Nginx |

## 端口约定

本机已占用 80/443/5432/55432/55433/8081-8088/18082 等端口，本项目统一使用以下端口：

| 用途 | 端口 |
|---|---|
| FastAPI（开发直连） | 8010 |
| Web 开发服务（Vite） | 5174 |
| PostgreSQL + PostGIS（容器映射） | 55434 |
| Keycloak | 18083 |
| RabbitMQ（预留，P3） | 5673 / 15673 |
| Redis（预留，P3） | 6380 |
| MinIO（预留，P4） | 9010 / 9011 |
| Nginx 统一入口 | 8090 |

## 环境要求

- Arch Linux WSL2 + Docker 29+（含 compose 插件）
- uv（管理 Python 3.13 与虚拟环境）
- Node 22+ 与 pnpm 10+
- JDK 17 与 Android SDK 35（仅构建 Android 时需要）

## 包源说明（本机实测）

`pypi.org` 与 Docker Hub 直连不可用时：

- Python 依赖走阿里云镜像，已固化在 [pyproject.toml](file:///home/archuser/projects/intersection-asset-ops/backend/pyproject.toml) 的 `[[tool.uv.index]]`；
- Docker 镜像走本机已配置的 registry 镜像；
- 前端依赖使用 `https://registry.npmmirror.com`（见 `frontend/.npmrc`）。

## 快速开始

```bash
cp .env.example .env          # 首次执行
make install                  # 创建 backend/.venv 并安装依赖
make dev-up                   # 启动 PostGIS（55434）与 Keycloak（18083）
make migrate                  # Alembic 升级到最新版本
make seed                     # 写入基础字典数据（幂等）
make api                      # 启动 API：http://127.0.0.1:8010
make web-install              # 安装 Web 管理端依赖（pnpm）
make web                      # 启动 Web 管理端：http://127.0.0.1:5174
```

自检：

```bash
curl http://127.0.0.1:8010/health
curl http://127.0.0.1:8010/health/ready     # 校验数据库连通
```

## 认证与开发账号

Keycloak 启动时自动导入 `intersection-asset-ops` 域（`deploy/keycloak/realm-export.json`）：

- 管理控制台：http://127.0.0.1:18083 （账号 `KEYCLOAK_ADMIN` / `KEYCLOAK_ADMIN_PASSWORD`）
- 客户端：`iao-web`（Web，PKCE）、`iao-android`（App，PKCE），访问令牌 audience 为 `iao-api`
- 开发用户（仅开发域）：`admin` / `sysadmin` / `planner` / `ops` / `approver` / `viewer`，口令为开发默认值（见 `Makefile` 的 `KEYCLOAK_DEV_PASSWORD`）；仅用于本地联调，禁止用于任何共享或生产环境

```bash
make token u=planner            # 输出 Keycloak token JSON
TOKEN=$(make token u=planner | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8010/api/v1/auth/me
```

`AUTH_ENABLED=false` 只允许在 local/test/dev 环境使用；其他环境启动即报错。

## Web 管理端

Vite + React + TypeScript，使用 Keycloak `iao-web` 客户端以 OIDC PKCE 登录，通过 `/api` 代理访问后端。

- 打开 http://127.0.0.1:5174 ，点击「使用统一认证登录」
- 现有页面（P0 保持可用）：平台概览、路口管理、自动规划、Sub 扩容与网络实施确认、地址池、VLAN、地址段、设备、批量导入、变更审批、审计日志、系统设置、全局搜索
- P1 新增资产模块页面：组织与区域、路口与位置、分类与型号、资产台账（基于 Ant Design）
- P2 新增网络模块页面：网络资源（地址池 / VLAN / 网段 / IP 地址）、拓扑（接口、链路与拓扑图）
- P3 新增运维模块页面：设备状态（监控源 / 资产映射 / 状态快照）、实时告警、工单
- P4 新增自动化与库存页面：自动化执行（模板 / 申请审批）、备件库存（备件 / 仓库 / 出入库）
- P5 新增智能辅助与可视页面：智能辅助建议、运行大屏（指标 + 站点点位示意）
- 前端环境变量见 `frontend/.env.example`；`VITE_KEYCLOAK_URL` 需与根 `.env` 的 `KEYCLOAK_BASE_URL` 一致（本机为 `18083`）
- Vite 将 `/api` 代理到 `http://127.0.0.1:8010`

## 资产主数据（P1）

- 数据库：新增 `org` / `site` / `asset` 三个 schema 与 10 张表，迁移 `0003_asset_master`、`0004_asset_audit_ops`
- API：`/api/v1/orgs`、`/api/v1/sites`、`/api/v1/models`、`/api/v1/assets`，详见 [资产主数据 API](docs/api/asset-master.md)
- 数据模型与资产状态机：详见 [资产主数据模型](docs/database/asset-master.md)
- 资产状态只能通过 `POST /assets/{id}/transitions` 迁移，迁移、领用、归还均写入生命周期事件与审计日志

## 网络资源与拓扑（P2）

- 数据库：新增 `ipam` / `topology` 两个 schema 与 9 张表，迁移 `0005_ipam_topology`、`0006_legacy_ipam_data`
- 旧数据迁移：组织/区域/路口/设备/网络域/地址池/VLAN/网段/设备 IP/保留地址按 UUID 映射到新 schema，幂等可重跑
- API：`/api/v1/ipam`（网络域、地址池、VLAN、网段、IP 绑定）与 `/api/v1/topology`（接口、链路、图形数据），详见 [网络资源与拓扑 API](docs/api/ipam-topology.md)
- 数据模型与约束：详见 [网络资源与拓扑模型](docs/database/ipam-topology.md)
- 新页面：`/network`（网络资源）、`/topology`（拓扑图与接口链路维护），旧 IPAM 页面继续可用

## 监控、告警与工单（P3）

- 数据库：新增 `monitoring` / `itsm` 两个 schema 与 6 张表，迁移 `0007_monitoring_itsm`
- 监控接入：监控源（Zabbix / LibreNMS / SNMP / 人工上报）、资产映射、状态快照与设备在线总览
- 告警闭环：按外部告警号幂等上报、确认、解决，转工单时同步生成事件记录，一个告警只允许转一次
- 工单状态机：`OPEN → ASSIGNED → IN_PROGRESS → PENDING_VERIFY → CLOSED`，仅 `OPEN`/`ASSIGNED` 可取消，指派需处理人、关闭需处理结果
- API：`/api/v1/monitoring`、`/api/v1/alerts`、`/api/v1/work-orders`，详见 [监控、告警与工单 API](docs/api/monitoring-itsm.md)
- 数据模型与状态机：详见 [监控、告警与工单模型](docs/database/monitoring-itsm.md)
- 新页面：`/monitoring`（设备状态）、`/alerts`（实时告警）、`/work-orders`（工单）

## 自动化执行与备件库存（P4）

- 数据库：新增 `automation` / `inventory` 两个 schema 与 6 张表，迁移 `0008_automation_inventory`
- 自动化闭环：模板维护 → 提交执行申请 → 审批通过/驳回 → 登记执行开始与结果；平台不直接控制设备
- 安全约束：所有执行必须审批，审批与执行结果全部审计，AI 无设备控制权
- 备件库存：仓库与备件目录、按仓库库存明细、入库/出库/盘点流水，库存不足与重复盘点由服务层拒绝
- API：`/api/v1/automation`、`/api/v1/inventory`，详见 [自动化与备件库存 API](docs/api/automation-inventory.md)
- 数据模型与状态机：详见 [自动化与备件库存模型](docs/database/automation-inventory.md)
- 新页面：`/automation`（自动化执行）、`/inventory`（备件库存）
- 种子内置 `MAIN` 备件总仓与光模块、电源、网线三类常用备件

## 智能辅助与 GIS/大屏（P5）

- 数据库：新增 `ai` schema 与建议表 `ai.insight_recommendations`，迁移 `0009_ai_insights`
- 规则引擎：离线设备、未处理高优告警、低于安全库存、逾期工单四类规则，生成可解释建议
- 建议治理：按 `(规则, 业务对象)` 去重；确认/忽略人工处置；问题消失自动解决，再次出现重新打开
- 安全边界：建议只读生成，不包含设备控制或自动执行入口，所有处置落审计
- GIS：基于站点经纬度聚合资产在线分布、告警与工单压力，无需 PostGIS
- API：`/api/v1/ai/recommendations`、`/api/v1/gis/overview`，详见 [智能辅助与 GIS API](docs/api/ai-gis.md)
- 数据模型与规则：详见 [智能辅助与 GIS 模型](docs/database/ai-gis.md)
- 新页面：`/ai-insights`（智能辅助）、`/screen`（运行大屏）
- 种子数据内置 `MANUAL` 人工上报监控源，未接入外部监控系统时也可登记状态与告警

## 现场巡检与移动工单（P6）

- 数据库：新增 `inspection` schema 与 3 张表，迁移 `0010_inspection`
- 巡检计划：检查项清单（JSONB）、周期、站点/资产范围与启停；停用计划不可再建任务
- 巡检闭环：计划 → 建任务 → 开始 → 逐项判定（正常/异常/跳过）→ 提交结论；必填项未判定拒绝提交
- 异常转工单：存在异常项时自动创建 `INSPECTION` 类型工单并回填工单号；无异常不允许转单
- 安全约束：巡检只做现场登记，不含设备控制；计划与任务写操作按规划/运维角色隔离并全部审计
- API：`/api/v1/inspection`，详见 [现场巡检 API](docs/api/inspection.md)
- 数据模型与状态机：详见 [现场巡检模型](docs/database/inspection.md)
- 种子内置「路口设备月度巡检」计划（6 个检查项）
- Android 新增「巡检」「工单」两个页签：巡检列表与逐项提交、异常转工单、工单指派/开始/提交验收/关闭

## 生产化部署、迁移与备份（P7）

- 生产编排：`deploy/docker-compose.prod.yml`（db / keycloak / migrate / api / gateway），Nginx 统一入口 8090
- 内外地址分离：API 以 `http://keycloak:8080` 取 JWKS，令牌 `iss` 使用 `KEYCLOAK_ISSUER_URL` 对外地址
- 旧数据迁移：`python -m app.tools.legacy_migration apply|verify`，逐表核对 14 项并输出 JSON 报告
- 备份恢复：`make backup` / `make restore`，pg_dump 全量 + SHA256 + 逐表行数清单，默认恢复到演练库
- 冒烟与验收：`make smoke` 覆盖入口、探针、认证与 P1–P7 只读接口
- 文档：[生产部署](file:///home/archuser/projects/intersection-asset-ops/docs/deployment/production.md)、[旧数据迁移](file:///home/archuser/projects/intersection-asset-ops/docs/operations/legacy-migration.md)、[备份与恢复](file:///home/archuser/projects/intersection-asset-ops/docs/operations/backup-restore.md)、[P7 验收](file:///home/archuser/projects/intersection-asset-ops/docs/acceptance/p7-acceptance.md)

## Android 移动端

`android/` 为 Kotlin + Jetpack Compose 工程，P6 起从只读查询扩展为现场巡检与工单处理。

- 登录：Keycloak OIDC 授权码 + PKCE（client `iao-android`，回调 `com.tj.ipam://oauth2redirect`）
- 构建：`make android-build` 生成 `app/build/outputs/apk/debug/app-debug.apk`，`make android-test` 运行单元测试
- 联调地址：模拟器默认 API `http://10.0.2.2:8010/api/v1/`、认证 `http://10.0.2.2:18083/realms/intersection-asset-ops`；可用 `-Piao.apiBaseUrl=... -Piao.oidcIssuer=...` 覆盖
- 本地联调时令牌 `iss` 为模拟器地址，后端需以 `KEYCLOAK_ISSUER_URL=http://10.0.2.2:18083/realms/intersection-asset-ops` 启动，否则移动端会提示「访问令牌无效或已过期」
- 页签：总览、巡检、工单、路口、设备、搜索；地址段仍可从路口详情、总览与搜索结果进入
- 包名与回调 scheme 保持 `com.tj.ipam` 以兼容 Keycloak 客户端配置，应用显示名改为「IAOMP 现场运维」

## 常用命令

| 命令 | 说明 |
|---|---|
| `make dev-up` / `make dev-down` | 启停开发依赖容器（PostGIS + Keycloak） |
| `make auth-logs` | 查看 Keycloak 日志 |
| `make token u=NAME` | 获取开发用户访问令牌 |
| `make migrate` / `make migrate-down` | Alembic 升级 / 回退到 base |
| `make revision m="msg"` | 生成迁移脚本 |
| `make api` | 本地启动 API（热重载，8010） |
| `make web-install` / `make web` / `make web-build` | 安装依赖 / 启动 Web / 构建 Web |
| `make web-lint` / `make web-test` | 前端 ESLint / Vitest |
| `make android-build` / `make android-test` | 构建 Debug APK / 运行 Android 单元测试 |
| `make prod-up` / `make prod-down` | 构建并启停生产栈（统一入口 8090） |
| `make prod-config` / `make prod-ps` | 校验生产 compose / 查看生产栈状态 |
| `make prod-seed` | 生产库写入基础字典（幂等） |
| `make backup` / `make restore` | 备份生产库 / 恢复到演练库并核对 |
| `make smoke` | 对 `http://127.0.0.1:8090` 执行部署冒烟 |
| `make test` | 运行后端测试 |
| `make lint` / `make fmt` | ruff 检查 / 格式化 |
| `make check` | lint + test |

## 目录结构

```
backend/     FastAPI 应用、迁移、测试（P0 起新增 app/{common,modules,integrations,workers} 骨架）
database/    PostgreSQL 初始化脚本（扩展安装）
deploy/      docker-compose（dev/prod）、Keycloak realm、Nginx 入口
frontend/    React 管理端
android/     Kotlin Compose 移动端
scripts/     迁移演练、备份恢复、部署冒烟脚本
reports/     迁移核对报告输出（不入库）
docs/        需求、架构、数据库、API、安全、部署、集成、运维、测试、验收、审计
.github/     CI 质量门禁（backend / frontend / android / compose）
```

## 文档索引

- [基线审计报告](file:///home/archuser/projects/intersection-asset-ops/docs/audit/baseline-audit.md)
- [生产部署](file:///home/archuser/projects/intersection-asset-ops/docs/deployment/production.md)
- [旧数据迁移与核对](file:///home/archuser/projects/intersection-asset-ops/docs/operations/legacy-migration.md)
- [备份与恢复](file:///home/archuser/projects/intersection-asset-ops/docs/operations/backup-restore.md)
- [P7 验收记录](file:///home/archuser/projects/intersection-asset-ops/docs/acceptance/p7-acceptance.md)
- 其余 `docs/requirements`、`docs/architecture`、`docs/database`、`docs/api`、`docs/security`、`docs/integration`、`docs/testing` 按批次逐步填充

## 交付边界

- P0 只交付基线审计、工程骨架、CI 与开发环境，不包含新业务模块。
- 旧库（55433/`ipam`）在 P7 前保持只读可用；新库（55434/`asset_ops`）为唯一开发目标库。
- 变更、自动化等写操作一律需要审批与审计，AI 不具备无限制设备控制权限。
