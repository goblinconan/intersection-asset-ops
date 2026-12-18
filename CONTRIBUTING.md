# 贡献指南

## 分支与提交

- 主干为 `main`，功能开发使用 `feat/<批次>-<主题>` 分支。
- 提交信息采用约定式前缀：`feat`、`fix`、`refactor`、`docs`、`test`、`chore`。
- 每批交付完成后提交一次，提交前必须跑通下述质量门禁。

## 质量门禁

```bash
make lint          # ruff
make test          # 后端 pytest（需 make dev-up + make migrate + make seed）
make web-lint      # ESLint
make web-test      # Vitest
make web-build     # tsc + vite build
make android-build # assembleDebug（需 JDK 17 与 Android SDK）
```

CI 会在 `.github/workflows` 中重复执行以上检查，本地不通过不建议推送。

## 代码约定

- 后端：`app/api` 只做参数校验与编排，业务规则放 `app/services`，SQLAlchemy 模型集中在 `app/models`；数据库结构变更必须提供 Alembic 迁移，并通过 `uv run alembic check`。
- 前端：P0 保留既有自研组件样式；P1 起新页面使用 Ant Design，旧页面渐进迁移。
- 数据库：新模块使用独立 schema，禁止跨模块直接写对方表；资产主数据统一以 `asset_id` 关联。
- 文档：架构、接口、迁移与验收变更同步更新 `docs/` 对应目录。

## 数据与环境

- 开发库为 `asset_ops`（容器 `iao-dev-db`，端口 55434），不要直连或修改旧库 `ipam`（55433）。
- 旧数据迁移必须提供备份、映射、完整性校验与回滚方案，不能直接删表重建。
