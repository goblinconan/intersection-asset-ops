# P7 验收记录

- 验收时间：2026-12-18
- 验收范围：旧数据迁移、生产化部署、备份恢复演练、全栈质量门禁
- 版本：`1.0.0`（P7 为最终批次）

## 1. 交付物

| 交付物 | 位置 | 结论 |
|---|---|---|
| 迁移核对工具与命令行 | `backend/app/services/migrations/legacy_verify.py`、`backend/app/tools/legacy_migration.py` | 通过 |
| 生产编排 | `deploy/docker-compose.prod.yml`、`deploy/env.prod.example` | 通过 |
| 统一入口 | `deploy/nginx/Dockerfile`、`deploy/nginx/nginx.conf`、`deploy/nginx/conf.d/iao.conf` | 通过 |
| 后端镜像 | `backend/Dockerfile` | 通过 |
| Keycloak 独立库初始化 | `database/init/02-create-keycloak-db.sql` | 通过 |
| 迁移演练脚本 | `scripts/p7_migration_drill.sh` | 通过 |
| 备份 / 恢复 / 冒烟 | `scripts/backup.sh`、`scripts/restore.sh`、`scripts/smoke.sh` | 通过 |
| 文档 | `docs/deployment/production.md`、`docs/operations/legacy-migration.md`、`docs/operations/backup-restore.md` | 通过 |

## 2. 旧数据迁移演练

演练方式：将旧库 `ipam`（`55433`，Alembic `0002`）转储并恢复到独立演练库 `asset_ops_legacy_drill`，执行 `alembic upgrade head` 与 `legacy_migration verify`。

实测结果：

- 旧库转储 62,918 字节，恢复后版本 `0002_change_request_cancel`
- `alembic upgrade head` 一次通过（`0003` → `0010`），`alembic check` 无差异
- 核对 14 项全部 `PASS`，缺失 0：组织 1、区域 4、路口 3、设备分类 6、资产 3、网络域 2、地址池 1、VLAN 2、网段 2、IP 绑定 2、设备型号 2、IP 地址 5、解绑历史 2、状态映射 0 不一致
- 报告：`reports/legacy-verify-rehearsal.json`

生产切换演练：生产栈停止 API 后，用同一份旧库备份重建 `asset_ops`，执行 `alembic upgrade head`，再跑种子与核对：

- 种子新增 19 条、跳过 22 条（旧库已迁移数据不覆盖）
- 生产库核对 14 项全部 `PASS`
- 报告：`reports/legacy-verify-production.json`

## 3. 生产部署验证

- 生产栈服务：`db`、`keycloak`、`migrate`、`api`、`gateway`，全部 `Up`，`api`、`db` 为 `healthy`
- `migrate` 一次性任务先于 API 完成 `alembic upgrade head`，`api` 依赖其成功退出
- Keycloak 26.1.5 以 `start` + PostgreSQL 独立库运行，realm `intersection-asset-ops` 导入成功
- 入口 `http://127.0.0.1:8090`：`/healthz`、`/health`（`version=1.0.0`、`env=production`）、`/health/ready` 均正常
- 前端单页、`/api`、`/realms` 均通过统一入口访问，数据库 / Keycloak / API 未暴露宿主端口

## 4. 备份恢复演练

- 备份：`backups/iao-asset_ops-20261218-220402.dump`，186,436 字节，SHA256 `ebaacf28…89159`，`pg_restore --list` 可读 412 个对象
- 备份记录写入 `public.backup_records`（类型 `FULL`、状态 `SUCCESS`、含大小、路径、校验和与保留期）
- 恢复：校验和匹配后恢复到 `asset_ops_restore_drill`，耗时 1 秒
- 逐表核对全部 `PASS`：组织 1、路口 3、旧设备 3、旧设备 IP 2、资产 3、网段 2、IP 地址 5、工单 0、巡检任务 0、审计 23
- 迁移版本一致：`0010_inspection`
- 演练库在核对后已删除，避免生产环境保留数据副本

## 5. 质量门禁

| 项目 | 命令 | 结论 |
|---|---|---|
| 后端静态检查 | `uv run ruff check .` | 通过 |
| 后端测试 | `uv run pytest` | 通过（200 项，含迁移核对与 CLI 新增用例） |
| 迁移一致性 | `uv run alembic check` | 通过 |
| 前端检查 | `pnpm lint` / `pnpm test` | 通过（0 error，3 项测试） |
| 前端构建 | 入口镜像构建内 `pnpm build` | 通过 |
| Android 构建 | `./gradlew :app:assembleDebug` | 通过（BUILD SUCCESSFUL） |
| 编排校验 | `docker compose config -q`（dev/prod） | 通过 |
| 部署冒烟 | `bash scripts/smoke.sh` | 29 项通过，0 失败 |

## 6. 结论

P7 交付项全部完成并通过实测：旧数据迁移可重复执行且逐表可核对，生产栈可一键构建启动并只暴露统一入口，备份可恢复且行数与迁移版本一致，全栈质量门禁与移动端构建通过，版本统一为 `1.0.0`。

遗留事项：TLS 证书与公网暴露由宿主负载均衡承担；备份异地容灾需接入对象存储；Keycloak 管理控制台未通过入口暴露。
