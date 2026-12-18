# 基线审计报告（P0）

- 审计对象：`intersection-ipam`（HEAD `a8c3933`，工作树干净）迁移至 `intersection-asset-ops`
- 审计时间：2026-12-18
- 审计依据：升级设计方案 §13「对现有 IPAM 工程的升级处理方案」九项核验
- 结论摘要：**可作为升级基线**。代码、迁移、鉴权、CRUD、移动端为真实实现，非脚手架；主要缺口集中在校验自动化、schema 划分、部署形态与数据迁移，逐项在 P1 起闭环。

## 1. 仓库与目录完整性

| 项 | 实测 |
|---|---|
| 来源仓库 | `/home/archuser/projects/intersection-ipam`，`git clone` 保留全部历史，`origin` 已移除 |
| 后端 | `backend/app` 46 个 Python 文件，路由 42 个，模型 18 张表，测试 17 个文件 |
| 前端 | `frontend/src` 17 个页面 + 自研 UI 组件 + `styles.css`，无组件库、无状态管理库 |
| Android | 21 个 Kotlin 文件，含 AppAuth 登录与 8 个查询页面 |
| 部署 | `deploy/docker-compose.dev.yml`（db + keycloak）、`deploy/keycloak/realm-export.json` |
| 数据库脚本 | `database/init/01-extensions.sql`（仅扩展安装） |
| 缺失 | `docs/` 各子目录为空；`.github/workflows` 为空；无 SECURITY / CONTRIBUTING / CHANGELOG；前端无 lint 与测试 |

判定：**通过（有缺口）**。目录在 P0 已补齐骨架，文档在 P1 起按目录填充。

## 2. SQL DDL 与 ORM 一致性

- 仓库内**不存在独立 DDL 文件**，`database/` 只有扩展安装脚本；表结构唯一权威来源为 Alembic 迁移与 SQLAlchemy 模型。
- 迁移 `0001_initial_schema.py` 建 18 张表，与 `app/models` 中 18 个 `__tablename__` 一一对应：`organizations`、`regions`、`network_domains`、`intersections`、`intersection_networks`、`ip_pools`、`subnets`、`vlans`、`ip_reservations`、`device_types`、`devices`、`device_ips`、`import_jobs`、`import_errors`、`audit_logs`、`change_requests`、`system_configs`、`backup_records`。
- `migrations/env.py` 已启用 `compare_type=True`，类型漂移可被检出。
- 实测 `uv run alembic check`：`No new upgrade operations detected.`

判定：**通过**。P0 已补充 PostGIS 系统表（`spatial_ref_sys` 等）排除规则，避免扩展表被误判为待删除。

## 3. Alembic 初始迁移与升级迁移

- `0001_initial`（初始业务表结构）→ `0002_change_request_cancel`（变更单撤销原因），线性无分叉。
- 连接串由 `app.core.config.settings.database_url` 注入，不依赖 `alembic.ini` 占位值。
- 实测：新库 `asset_ops` 执行 `alembic upgrade head` 成功，`alembic current` 为 `0002_change_request_cancel (head)`。

判定：**通过**。缺口：无 downgrade 回归测试；P1 起每个新 schema 迁移必须附带 downgrade 与回滚验证记录。

## 4. IPAM 并发安全

- 存在 `backend/tests/test_ipam_concurrency.py`，覆盖并发分配冲突场景。
- 迁移中使用了 PostgreSQL 排他约束（依赖 `btree_gist`）防止地址段重叠。
- 开发库已安装 `btree_gist 1.7`，约束在新库随迁移创建。

判定：**通过（待迁移后复验）**。P2 将 IPAM 迁入独立 schema 时需重跑并发用例，并补充真实双连接压测记录。

## 5. Keycloak OIDC 真实性

- `app/core/security.py` 校验 Issuer、Audience 与 JWKS 签名，含时间容差；`tests/test_auth.py` 覆盖错误 issuer 等负向用例。
- P0 已将开发域切换为 `intersection-asset-ops`（端口 18083），客户端 `iao-web` / `iao-android`，audience `iao-api`。
- 实测：
  - `GET /realms/intersection-asset-ops/.well-known/openid-configuration` → 200
  - 密码模式获取令牌成功
  - `GET /api/v1/auth/me` → `{"username":"planner","roles":["PLANNER"],...}`
  - 未带令牌访问业务接口 → 401

判定：**通过**。缺口：开发域账号口令直接写在 realm 导入文件中，P1 改为环境变量注入后再导入；角色矩阵需按 IAOMP 岗位（资产管理员、巡检员、工单派单员等）扩展。

## 6. Web 真实 CRUD 与权限控制

- 17 个页面、42 个接口，覆盖路口、地址池、VLAN、地址段、设备、批量导入、变更审批、审计日志、系统设置、全局搜索。
- 写操作按角色守卫（`SUPER_ADMIN` / `SYSTEM_ADMIN` / `PLANNER` / `OPS` / `APPROVER`），审批链含双人复核与自审拦截。
- 实测 `pnpm build` 通过，产物 `index-*.js` 394.84 kB（gzip 114.70 kB）。

判定：**通过**。缺口：无前端自动化测试（P0 已补 ESLint 10 + Vitest 5，先覆盖工具函数）；无 Ant Design，页面样式为自研 CSS；无全局状态管理，页面间数据靠各自请求。

## 7. Android 真实 OIDC 与 API 接入

- AppAuth 授权码 + PKCE，回调 `com.tj.ipam://oauth2redirect`，令牌加密存储并按需刷新；接口复用 `/api/v1`，未新增后端接口。
- P0 已把构建默认值切换到新端口（8010/18083）与新 client（`iao-android`）。
- 实测：`:app:testDebugUnitTest` 与 `:app:assembleDebug` 通过（见 §10 验收记录）。

判定：**通过（构建与单测）**。缺口：包名仍为 `com.tj.ipam`；模拟器运行期登录沿用 B7 验收结论，P6 移动端扩展时复验。

## 8. Docker Compose 完整启动、迁移与健康检查

- 现状：仅 dev compose（`db` + `keycloak`），无 Nginx、无 Worker、无 RabbitMQ/Redis/MinIO、无生产 compose。
- P0 实测：`docker compose -f deploy/docker-compose.dev.yml --env-file .env up -d` 成功；`/health` 返回 `{"status":"ok","app":"IAOMP"}`，`/health/ready` 返回 `{"status":"ready","database":"up"}`。
- 迁移与种子数据目前为手工 `make migrate` / `make seed`，未纳入 compose 启动流程。

判定：**通过（dev 形态）**。缺口：缺少一键「启动 → 迁移 → 健康检查」闭环；P3 起补 Worker/消息/对象存储与 Nginx 统一入口，P7 补生产 compose 与备份容器。

## 9. 旧数据向新模型迁移的可行性

| 项 | 实测 |
|---|---|
| 旧库 | 容器 `ipam-dev-db`（`postgres:17`，端口 55433），库 `ipam`，Alembic `0002`，18 张业务表 + `alembic_version` |
| 新库 | 容器 `iao-dev-db`（`postgis/postgis:17-3.5`，端口 55434），库 `asset_ops`，Alembic `0002` |
| Schema 规划 | 设计需 15 个逻辑 schema，现库全部位于 `public`；P1 起新模块用独立 schema，旧表 P2/P3 分批迁移 |
| 迁移资产 | 目前无映射表、无迁移脚本、无校验脚本、无回滚方案 |

判定：**可行但尚未实施**。P7 前必须补齐：旧库全量备份、旧表→新表字段映射、迁移脚本、完整性校验（行数/主外键/唯一约束/枚举值）、失败回滚、新旧并行比对、切换与回退演练。

## 10. P0 验收记录

| 检查 | 命令 | 结果 |
|---|---|---|
| 后端静态检查 | `uv run ruff check .` | All checks passed |
| 迁移一致性 | `uv run alembic check` | No new upgrade operations detected |
| 后端测试 | `uv run pytest` | 153 passed |
| 前端 lint | `pnpm lint` | 0 error / 2 warning（`useQuery` 依赖数组，P1 重写） |
| 前端单测 | `pnpm test` | 3 passed |
| 前端构建 | `pnpm build` | 通过 |
| Android | `./gradlew :app:testDebugUnitTest :app:assembleDebug` | 通过，产出 `app-debug.apk` |
| 数据库扩展 | `select extname, extversion from pg_extension` | `btree_gist 1.7`、`ltree 1.3`、`pgcrypto 1.3`、`postgis 3.5.2` |
| 镜像可用性 | `docker pull postgis/postgis:17-3.5` | 成功，digest `sha256:01a6a70e41e6c4467c8f55f6063555ed72db2d6662cd0d571040d42eadaeb6f6` |
| 鉴权链路 | Keycloak token → `/api/v1/auth/me` | 200，`roles=["PLANNER"]`；未带令牌 401 |

## 11. 端口与资源基线

| 用途 | 端口 | 状态 |
|---|---|---|
| FastAPI | 8010 | 本批启用（8000 被 Windows 侧进程占用） |
| Vite | 5174 | 本批启用（5173 被旧前端占用） |
| PostgreSQL + PostGIS | 55434 | 本批启用（5432 / 55432 / 55433 已占用） |
| Keycloak | 18083 | 本批启用（8082 被 nginx、18082 被旧 realm 占用） |
| RabbitMQ / Redis / MinIO | 5673·15673 / 6380 / 9010·9011 | 预留，P3/P4 启用 |
| Nginx 统一入口 | 8090 | 预留，P7 启用 |

常驻容器（勿动）：`jms_*`（jumpserver，80/443/5432/8082）、`smart-intersection-*`（55432/18830）、`mcp-mysql`（13306）、旧 `ipam-dev-*`（55433/18082）。

## 12. 风险与处理

| 风险 | 处理 |
|---|---|
| 新旧库并行导致配置串库 | 新仓 `.env` 独立指向 55434/`asset_ops`；旧库在 P7 前只读；`alembic.ini` 占位同步更新 |
| PostGIS 系统表污染迁移比对 | `migrations/env.py` 已排除 `spatial_ref_sys` 等扩展表 |
| 开发口令入库 | P1 改为环境变量注入，仓库只保留占位符 |
| 前端历史代码触发新 lint 规则 | 先禁用 `react-hooks/set-state-in-effect`，P1–P2 页面重写时恢复该规则 |
| 900 路口规模下监控数据写业务库 | 监控指标与业务表分离，P3 引入时序落库策略 |
| 自动化误操作现场设备 | 执行器独立容器与凭据库，审批 + 维护窗口 + 回滚方案（P4） |

## 13. 进入 P1 的前置条件

1. 本报告 §10 全部通过（已满足）。
2. P1 开工前确认：`asset`/`org`/`site` 三个 schema 的字段口径与旧表映射草案。
3. 前端引入 Ant Design 时保持旧页面可用，按批次替换。
