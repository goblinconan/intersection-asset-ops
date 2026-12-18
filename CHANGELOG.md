# 变更记录

## 1.0.0 — P7 旧数据迁移、生产化部署与验收

### 新增

- 生产编排 `deploy/docker-compose.prod.yml`：PostGIS、Keycloak（独立 PostgreSQL 库）、一次性 `migrate`、API 与统一入口，仅入口暴露 `127.0.0.1:8090`。
- Nginx 统一入口镜像：构建 Web 静态资源并提供 `/api`、`/realms`、`/resources` 反向代理，包含 gzip、静态资源长缓存、SPA 回退与安全响应头。
- 后端生产镜像 `backend/Dockerfile`：Python 3.13 + uv 锁定依赖，内置 `/health` 容器健康检查。
- Keycloak 首次初始化创建独立库（`database/init/02-create-keycloak-db.sql`），认证数据与业务数据隔离。
- 旧数据迁移核对工具 `app.services.migrations.legacy_verify` 与命令行 `app.tools.legacy_migration`：14 项逐表核对，输出 JSON 报告，缺失即失败退出。
- 迁移演练脚本 `scripts/p7_migration_drill.sh`：旧库转储 → 独立演练库恢复 → Alembic 升级 → `alembic check` → 核对报告。
- 备份脚本 `scripts/backup.sh`：pg_dump 全量、SHA256、逐表行数清单、`backup_records` 登记与保留期清理。
- 恢复脚本 `scripts/restore.sh`：校验校验和、默认恢复到演练库、逐表行数与迁移版本核对，覆盖生产库需显式授权。
- 部署冒烟脚本 `scripts/smoke.sh`：入口、健康探针、OIDC、令牌、P1–P7 只读接口与前端首页。
- 新增部署与运维文档：`docs/deployment/production.md`、`docs/operations/legacy-migration.md`、`docs/operations/backup-restore.md`、`docs/acceptance/p7-acceptance.md`。

### 变更

- 新增 `KEYCLOAK_ISSUER_URL`：区分令牌 `iss`（对外统一入口）与 JWKS 拉取地址（容器内网），生产 API 不再依赖对外地址访问 Keycloak。
- `iao-web` 客户端回跳地址补充 `8090` 入口；开发环境 `5174` 保持可用。
- `Makefile` 新增 `prod-*`、`backup`、`restore`、`smoke` 目标。
- compose CI 增加生产编排校验与运维脚本语法检查。
- 版本统一升级为 `1.0.0`（后端、前端、Android `versionName`、镜像标签）。

### 已知限制

- 生产入口默认监听回环地址，TLS 与公网暴露由宿主 Nginx/负载均衡承担，compose 未内置证书管理。
- Keycloak 管理控制台未通过统一入口暴露，需运维通道访问。
- 备份为单机本地目录，异地容灾需自行同步到对象存储或备份服务器。
- 旧库切换后保留只读，历史导入任务、变更审批与审计不迁移，仍在旧系统查询。

## 0.8.0 — P6 现场巡检与移动工单

### 新增

- 数据库新增 `inspection` schema 与 3 张表（迁移 `0010_inspection`）：巡检计划、巡检任务、巡检检查项。
- 巡检计划维护检查项清单（JSONB）、周期、站点/资产范围与启停；检查项键在计划内唯一。
- 巡检任务从计划实例化检查项，状态机 `PLANNED → IN_PROGRESS → COMPLETED`，待开始与进行中可取消。
- 现场逐项判定 `OK / ABNORMAL / SKIPPED`；必填项未判定拒绝提交，选填项未判定自动记跳过。
- 巡检结果由检查项汇总，存在异常即为 `ABNORMAL`；异常可自动转 `INSPECTION` 类型工单并回填工单号，无异常不允许转单。
- 后端新增 `/api/v1/inspection`：计划维护、任务创建/查询、开始、提交、取消与统计；写操作按规划/运维角色隔离并全部落审计。
- 种子内置「路口设备月度巡检」计划（机柜、网络、视频、信号、供电、环境 6 项）。
- Android 新增「巡检」「工单」页签：巡检列表按状态筛选、逐项判定与提交、异常自动转工单；工单列表与详情支持指派、开始处理、提交验收、关闭与取消。
- 新增文档 `docs/database/inspection.md` 与 `docs/api/inspection.md`。

### 变更

- Android 底部页签调整为总览、巡检、工单、路口、设备、搜索；地址段入口保留在路口详情、总览与搜索结果中。
- 移动端补充巡检、工单、优先级与结果状态文案；应用显示名调整为「IAOMP 现场运维」。
- Android `versionName` 升级为 `0.2.0`。

### 已知限制

- 巡检不包含设备控制能力，仅登记现场结果。
- 尚未采集巡检照片、定位与离线缓存，提交需要网络连接；计划任务按需人工创建，未提供自动排期。
- Web 管理端暂未新增巡检页面，当前通过 API 与移动端完成巡检闭环。
- 包名与 OIDC 回调 scheme 保持 `com.tj.ipam`，以兼容既有 Keycloak 客户端配置。

## 0.7.0 — P5 智能辅助与 GIS/大屏

### 新增

- 数据库新增 `ai` schema 与 `ai.insight_recommendations`（迁移 `0009_ai_insights`），建议保留规则编码、去重键与 JSONB 证据。
- 规则引擎四类建议：离线设备、未处理高优告警、低于安全库存、逾期工单；单规则单次最多 100 条。
- 建议治理：确认/忽略人工处置；已忽略不重复打扰；问题消失自动置为已解决，再次出现重新打开。
- 所有建议生成与处置写入审计，AI 能力保持只读，不提供设备控制或自动执行入口。
- GIS 总览 `/api/v1/gis/overview`：站点坐标、资产在线分布、告警/工单压力、缺货与建议指标。
- 前端新增「智能与可视」导航与两个页面：智能辅助（规则运行、筛选、确认/忽略、证据查看）、运行大屏（指标、SVG 站点分布、离线与压力关注）。
- 新增文档 `docs/database/ai-gis.md` 与 `docs/api/ai-gis.md`。

### 变更

- GIS 直接使用站点数值经纬度，不引入 PostGIS 依赖；前端以归一化坐标绘制点位示意图。

### 已知限制

- 当前为可解释规则引擎，未接入外部大模型；建议文案与证据均为确定性输出。
- 大屏为点位示意图，未接入瓦片底图、围栏与空间分析；未标注经纬度的站点需在档案中补充。
- 建议未提供订阅、通知与移动端推送。

## 0.6.0 — P4 自动化执行与备件库存

### 新增

- 数据库新增 `automation` / `inventory` 两个 schema 与 6 张表（迁移 `0008_automation_inventory`）：自动化模板、执行申请、仓库、备件、库存与流水。
- 自动化执行闭环：模板维护 → 提交申请 → 审批通过/驳回 → 登记开始与结果；状态机 `PENDING_APPROVAL → APPROVED → RUNNING → SUCCEEDED/FAILED`，仅待审批可驳回、仅已通过可开始。
- 执行申请支持 JSONB 参数快照、目标资产、风险等级与审批人留痕；平台只记录流程，不直接控制设备。
- 备件库存：仓库与备件目录、按仓库库存明细、入库/出库/盘点流水，流水记录变动前后数量并可关联工单。
- 库存规则：出库超过库存返回 409，盘点目标与当前一致返回 409，停用仓库禁止出入库。
- 后端新增 `/api/v1/automation`、`/api/v1/inventory`，写操作全部落审计；审批与执行登记按角色隔离。
- 前端新增「自动化与库存」导航与两个页面：自动化执行、备件库存。
- 种子内置 `MAIN` 备件总仓与光模块、电源模块、六类网线三类常用备件。
- 新增文档 `docs/database/automation-inventory.md` 与 `docs/api/automation-inventory.md`。

### 变更

- 执行申请号由服务端按 `AE-日期-随机后缀` 生成；工单关联出库用于核算故障消耗。

### 已知限制

- 自动化执行未接入真实设备协议与执行器，当前由运维人员在变更窗口执行后回填结果。
- 未实现多级审批、变更窗口校验与执行回滚脚本。
- 库存未实现批次、序列号与调拨流程，跨仓库调拨通过出库 + 入库实现。

## 0.5.0 — P3 监控、告警与工单运维

### 新增

- 数据库新增 `monitoring` / `itsm` 两个 schema 与 6 张表（迁移 `0007_monitoring_itsm`）：监控源、资产映射、状态快照、告警、工单与事件。
- 监控源支持 `ZABBIX` / `LIBRENMS` / `SNMP` / `MANUAL`，种子内置人工上报通道；资产映射按监控源约束外部对象与资产双唯一。
- 状态快照只追加，建立 `(asset_id, checked_at)` 索引；总览按每个资产最近一次快照统计在线/离线/未知/未采集。
- 告警以 `(source_id, external_id)` 幂等上报，支持确认、解决与重新打开；转工单时同步生成事件，一个告警只允许转一次。
- 工单状态机 `OPEN → ASSIGNED → IN_PROGRESS → PENDING_VERIFY → CLOSED`，仅 `OPEN`/`ASSIGNED` 可取消；指派需处理人，关闭需处理结果。
- 后端新增 `/api/v1/monitoring`、`/api/v1/alerts`、`/api/v1/work-orders`，全部写操作落审计日志。
- 前端新增「运维」导航与三个页面：设备状态、实时告警、工单。
- 新增文档 `docs/database/monitoring-itsm.md` 与 `docs/api/monitoring-itsm.md`。

### 变更

- 审计 `operation_type` 复用 `TRANSITION` 记录告警与工单状态流转。
- 工单号由服务端按 `WO-日期-随机后缀` 生成，避免并发序号竞争。

### 已知限制

- 外部监控系统尚未接入轮询任务，当前通过接口与页面人工上报状态与告警。
- 告警仅支持单级处理（确认/解决），升级、抑制与通知策略列入后续批次。
- 工单暂未接入附件与 SLA 计时，事件根因维护接口后续补充。

## 0.4.0 — P2 网络资源与拓扑

### 新增

- 数据库新增 `ipam` / `topology` 两个 schema、9 张表（迁移 `0005_ipam_topology`）：网络域、地址池、VLAN、网段、IP 地址、绑定历史，以及设备接口与链路。
- 迁移 `0006_legacy_ipam_data` 将旧 `public` 数据按 UUID 映射到 `org`/`site`/`asset`/`ipam` 新 schema，幂等可重跑，旧表保持不变。
- 地址池同网络域 CIDR 排他、网段全局排他、IP 绑定时间段排他，均由 GiST 约束兜底；VLAN 同域唯一、跨域可复用。
- 后端新增 `/api/v1/ipam` 与 `/api/v1/topology`：网络域、地址池、VLAN、网段容量、IP 登记/绑定/解绑/历史、接口与链路、拓扑图数据。
- 前端新增「网络资源」「拓扑」页面：地址池/VLAN/网段/IP 四个页签、接口与链路维护、SVG 基础拓扑图。
- 新增文档 `docs/database/ipam-topology.md` 与 `docs/api/ipam-topology.md`。

### 变更

- 旧设备台账迁移为资产：资产编号采用 `设备编号-路口编码`，状态按 `PLANNED/ONLINE/OFFLINE/FAULT/RETIRED` 映射。
- IP 绑定时间改为应用侧时钟写入，避免同一事务内 `now()` 相同导致排他约束误判。

### 已知限制

- 拓扑图为基础圆形布局，尚未引入力导向布局与 GIS 底图（P5 GIS 阶段处理）。
- 旧 `public` 表仍保留，待 P3/P4 完成切换后再评估下线。
- 前端主包继续增大，路由级拆包列入后续优化。

## 0.3.0 — P1 资产主数据

### 新增

- 数据库新增 `org`、`site`、`asset` 三个 schema 与 10 张表（迁移 `0003_asset_master`），覆盖组织、区域、路口、机房、机柜、设备分类、设备型号、资产台账、生命周期事件与领用记录。
- 资产状态机 `DRAFT → REGISTERED → IN_STOCK → ASSIGNED → INSTALLING → ACTIVE → MAINTENANCE → RETIRED → DISPOSED`，状态只能经迁移接口变更并强制校验原因。
- 迁移 `0004_asset_audit_ops` 扩展 `audit_logs.operation_type`，支持 `TRANSITION`、`ASSIGN`、`RETURN`。
- 后端新增 `/api/v1/orgs`、`/api/v1/sites`、`/api/v1/models`、`/api/v1/assets` 四组接口：列表分页与过滤、新建、更新、状态迁移、领用、归还、下拉选项与统计。
- 前端引入 Ant Design 6，新增「组织与区域」「路口与位置」「分类与型号」「资产台账」四个页面，并接入 `ConfigProvider` 中文语言包。
- 种子数据补充 6 类设备分类与 7 个常用设备型号（幂等写入）。
- 新增文档 `docs/database/asset-master.md` 与 `docs/api/asset-master.md`。

### 变更

- `migrations/env.py` 开启 `include_schemas`，使 `alembic check` 覆盖新建 schema。
- 新模块约束与索引统一由命名约定生成，避免重复前缀。

### 已知限制

- 旧 `public` 表的迁移仍在 P2/P3 进行，新旧组织/区域表暂时并存。
- 路口经纬度暂以数值列保存，PostGIS 几何列在 P5 GIS 阶段引入。
- 引入 Ant Design 后前端主包体积增至约 1.26 MB（gzip 387 KB），后续按路由拆包。

## 0.2.0 — P0 基线

### 新增

- 项目升级为「路口综合资产管理与运维平台（IAOMP）」，仓库迁移至 `intersection-asset-ops` 并保留既有提交历史。
- 开发数据库切换为 `postgis/postgis:17-3.5`，新库 `asset_ops`（端口 55434），初始化扩展 `btree_gist`、`pgcrypto`、`postgis`、`ltree`。
- Keycloak 新域 `intersection-asset-ops`（端口 18083），客户端 `iao-web` / `iao-android`，audience `iao-api`。
- 后端新增 `app/{common,modules,integrations,workers}` 模块骨架；前端新增 `src/{app,layouts,stores,hooks,types}` 分层目录；`docs/` 建立十一类文档目录。
- 前端新增 ESLint 与 Vitest 质量门禁；新增 `.github/workflows` 的 backend / frontend / android / compose 四套 CI。
- 新增 `docs/audit/baseline-audit.md` 基线审计报告。

### 变更

- 端口调整：API 8010、Vite 5174、PostgreSQL 55434、Keycloak 18083。
- `migrations/env.py` 排除 PostGIS 系统表（`spatial_ref_sys` 等），使 `alembic check` 保持无差异。

### 已知限制

- 业务表仍在 `public` schema，模块化 schema 划分在 P1–P3 分批迁移。
- Android 包名暂保留 `com.tj.ipam`，P6 统一命名。
