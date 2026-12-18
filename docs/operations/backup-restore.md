# 备份与恢复（P7）

覆盖备份范围、脚本用法、保留策略、恢复流程与演练要求。备份记录同时写入数据库 `public.backup_records`，可在系统管理接口查询。

## 1. 备份范围与策略

| 对象 | 方式 | 频率建议 | 保留 |
|---|---|---|---|
| 业务库 `asset_ops` | `pg_dump -Fc` 全量 | 每日 1 次 + 变更前手动 | 30 天（`RETENTION_DAYS`） |
| Keycloak 库 `keycloak` | 随全库备份或单独 `pg_dump` | 每周 1 次 | 30 天 |
| 配置文件 | `deploy/.env.prod`、realm 导出、Nginx 配置 | 变更时归档 | 长期 |
| 代码与镜像 | Git 标签 + 镜像标签 `iao-api:1.0.0`、`iao-gateway:1.0.0` | 每次发布 | 与版本同寿命 |

备份文件命名：`backups/iao-<库名>-<YYYYmmdd-HHMMSS>.dump`，同目录生成 `.sha256` 与 `.manifest.tsv`（关键表行数清单）。

## 2. 备份

```bash
make backup
# 等价于 bash scripts/backup.sh
```

脚本动作：

1. `pg_dump -Fc --no-owner --no-privileges` 导出到 `backups/`；
2. 计算 SHA256 写入同名 `.sha256`；
3. 采集关键表行数写入 `.manifest.tsv`（旧库、资产、网络、工单、巡检、审计、alembic 版本）；
4. `pg_restore --list` 校验备份文件可解析；
5. 写入 `public.backup_records`（类型 `FULL`、状态 `SUCCESS`、大小、路径、校验和、保留期）；
6. 删除超过保留期的 `iao-*.dump*` 文件。

可用变量：`BACKUP_CONTAINER`（默认 `iao-prod-db`）、`BACKUP_DIR`（默认 `backups/`）、`RETENTION_DAYS`（默认 30）。

备份记录查询：

```bash
TOKEN=$(make token u=sysadmin | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')
curl -H "Authorization: Bearer $TOKEN" 'http://127.0.0.1:8090/api/v1/system/backups?page=1&page_size=5'
```

## 3. 恢复

默认恢复到演练库 `asset_ops_restore_drill`，不会触碰生产库：

```bash
make restore                      # 最近一次备份
make restore BACKUP=backups/iao-asset_ops-20261218-213000.dump
```

脚本动作：

1. 校验 SHA256 与 `.sha256` 一致；
2. 重建演练库（先 `DROP DATABASE IF EXISTS`，再 `CREATE DATABASE`）；
3. `pg_restore --exit-on-error` 恢复；
4. 按 `.manifest.tsv` 逐表核对行数；
5. 核对 `alembic_version` 与备份一致；
6. 输出耗时与结论，任何一张表不一致即失败退出。

覆盖生产库属于高危操作，脚本强制要求显式参数：

```bash
bash scripts/restore.sh --backup backups/xxx.dump --target asset_ops --allow-overwrite
```

只有确认当前库可丢弃、且已完成交接与审计后才能执行。

## 4. 恢复演练要求

- 上线前至少完成 1 次完整演练，记录：备份大小、SHA256、恢复耗时、逐表行数、迁移版本。
- 之后每季度 1 次，演练记录归档到 `docs/operations/`。
- 演练库确认无误后清理：`DROP DATABASE asset_ops_restore_drill;`
- 恢复演练不替代备份可用性监控：建议每日巡检中检查最近一次 `backup_records.status` 为 `SUCCESS`。

## 5. 2026-12-18 演练记录

| 项目 | 结果 |
|---|---|
| 备份文件 | `backups/iao-asset_ops-20261218-220402.dump` |
| 大小 | 186,436 字节 |
| SHA256 | `ebaacf28e5323b282b2e46b498c8c25ef2d1f23593663855f544d7555dc89159` |
| 可读对象 | 412 个（`pg_restore --list`） |
| 恢复目标 | `asset_ops_restore_drill` |
| 恢复耗时 | 1 秒 |
| 行数核对 | 全部一致：组织 1、路口 3、旧设备 3、旧设备 IP 2、资产 3、网段 2、IP 地址 5、工单 0、巡检任务 0、审计 23 |
| 迁移版本 | 备份与恢复后均为 `0010_inspection` |
| 记录登记 | `public.backup_records` 新增 1 条 `FULL / SUCCESS` |

演练库在核对完成后已删除；生产库未受影响。

## 6. 故障处理

| 现象 | 处理 |
|---|---|
| 备份文件为空或 `pg_restore --list` 失败 | 丢弃该文件，检查磁盘与容器状态后重跑；不要登记成功记录 |
| 校验和不匹配 | 备份介质损坏，改用上一份备份并重做备份 |
| 恢复后行数不一致 | 检查是否使用了不同库的 manifest；确认无应用写入后再恢复 |
| 恢复到生产库后需要回退 | 用恢复前的备份重新恢复，并执行 `make smoke` |
| 磁盘空间不足 | 调整 `RETENTION_DAYS`，将 `backups/` 指向独立数据盘 |

## 7. 与运维流程的衔接

- 变更（IP 调整、批量导入、版本升级）前必须有一次成功备份，备份编号记录在变更单。
- 备份与恢复操作由运维角色执行，操作结论写入变更单；系统内 `backup_records` 作为补充证据。
- 备份文件含敏感数据，禁止放入代码仓库或公开对象存储；`backups/` 已在 `.gitignore` 中。
