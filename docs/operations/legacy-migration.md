# 旧数据迁移与核对（P7）

本文件描述从旧 IPAM 库（`55433/ipam`）迁移到新库（`55434/asset_ops`）的最终操作流程、核对口径与回退方式。迁移逻辑本身在 P2 已实现，P7 补齐命令行入口、逐表核对与演练记录。

## 1. 迁移能力

| 能力 | 位置 |
|---|---|
| 迁移语句（幂等） | `backend/app/services/migrations/legacy_ipam.py`，由迁移 `0006_legacy_ipam_data` 调用 |
| 逐表核对与报告 | `backend/app/services/migrations/legacy_verify.py` |
| 命令行入口 | `backend/app/tools/legacy_migration.py` |

```bash
cd backend
uv run python -m app.tools.legacy_migration verify --report ../reports/legacy-verify.json
uv run python -m app.tools.legacy_migration apply  --report ../reports/legacy-verify.json
```

- `verify` 只读，存在缺失项时退出码为 1；
- `apply` 先执行幂等迁移（带 advisory lock 防并发），再核对；
- 报告包含生成时间、逐项旧库行数、已迁移行数、目标表总行数、缺失行数、缺失样例与总体结论。

## 2. 迁移口径

| 旧 public 表 | 新 schema 表 | 核对方式 |
|---|---|---|
| `organizations` | `org.organizations` | UUID 主键 |
| `regions` | `org.regions` | UUID 主键 |
| `intersections` | `site.sites` | UUID 主键 |
| `device_types` | `asset.asset_categories` | UUID 主键 |
| `devices` | `asset.assets` | UUID 主键 + 状态映射 |
| `devices`（厂商型号去重） | `asset.device_models` | 自然键 `(vendor, model)` |
| `network_domains` | `ipam.network_domains` | UUID 主键 |
| `ip_pools` | `ipam.address_pools` | UUID 主键 |
| `vlans` | `ipam.vlans` | UUID 主键 |
| `subnets` | `ipam.prefixes` | UUID 主键 |
| `device_ips` + `ip_reservations` | `ipam.ip_addresses` | `(prefix_id, address)` 去重集合 |
| `device_ips` | `ipam.ip_bindings` | 旧绑定 UUID |
| 已释放绑定 | `ipam.ip_history` | `ip_id + UNBIND + occurred_at` |

状态映射：`PLANNED→REGISTERED`、`ONLINE→ACTIVE`、`OFFLINE/FAULT→MAINTENANCE`、`RETIRED→RETIRED`。资产编号为 `设备编号-路口编码`，保留旧设备 UUID。

## 3. 演练（推荐先做）

演练在独立库完成，不影响旧库与生产库：

```bash
bash scripts/p7_migration_drill.sh
```

脚本步骤：旧库 `pg_dump` → 新建 `asset_ops_legacy_drill` → `pg_restore` → `alembic upgrade head` → `alembic check` → `verify` 输出报告到 `reports/legacy-verify-rehearsal.json`。

## 4. 正式切换

1. **冻结写入**：旧系统进入维护窗口，撤销旧库写账号权限，确认无活跃写入连接。
2. **备份旧库**：`pg_dump -Fc`，记录 SHA256 与行数清单。
3. **迁移**：对新库执行 `alembic upgrade head`（含 `0006`），或对已升级库执行 `python -m app.tools.legacy_migration apply`。
4. **核对**：`verify` 报告全部 `PASS`，`failed` 为 0；抽查 10 个路口的地址段、设备与 IP 绑定。
5. **业务验收**：管理端与移动端按验收清单逐项确认。
6. **切换完成**：旧库置只读，保留至少一个备份周期。

## 5. 回退

- 迁移不删除旧表，旧数据保持原样；回退只需将应用指回旧系统，无需反向迁移。
- 新库可整体删除后用切换前备份重建。
- 若仅个别表缺失，修复后重跑 `apply`（幂等，不会重复写入）。

## 6. 已知边界

- 迁移不处理旧库的 Excel 导入任务、变更审批历史与审计日志，这些在旧系统保留查询；新库审计从 P1 起独立记录。
- 旧设备 IP 的 `device_ips` 一条记录对应一条绑定，同一 IP 多次绑定按行保留；地址表按 `(网段, 地址)` 去重。
- 旧库表不存在时核对项标记 `SKIPPED`，不会误报失败。

## 7. 2026-12-18 演练记录

| 项目 | 结果 |
|---|---|
| 旧库版本 | `0002_change_request_cancel` |
| 转储大小 | 62,918 字节（`pg_dump -Fc`） |
| 演练库升级 | `0003` → `0010_inspection` 一次通过 |
| `alembic check` | 无差异 |
| 核对结果 | 14 项全部通过，缺失 0 |
| 明细 | 组织 1、区域 4、路口 3、设备分类 6、资产 3、网络域 2、地址池 1、VLAN 2、网段 2、IP 绑定 2、设备型号 2、IP 地址 5、解绑历史 2 |
| 报告 | `reports/legacy-verify-rehearsal.json` |
| 生产切换 | 用同一备份重建生产库后升级、种子新增 19 条 / 跳过 22 条，生产库核对同样 14 项通过 |

演练库 `asset_ops_legacy_drill` 与生产切换后的核对报告 `reports/legacy-verify-production.json` 已归档；演练库在核对完成后删除。
