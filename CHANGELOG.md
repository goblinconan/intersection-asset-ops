# 变更记录

## 0.2.0 — P0 基线（进行中）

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
- 前端尚未引入 Ant Design。
