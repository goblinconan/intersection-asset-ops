# 变更记录

## 0.3.0 — P1 资产主数据（进行中）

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
