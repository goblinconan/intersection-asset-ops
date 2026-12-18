# 监控、告警与工单模型（P3）

P3 新增 `monitoring` 与 `itsm` 两个 schema，承接设备状态监控、告警处理与运维工单闭环。迁移脚本 `0007_monitoring_itsm` 建 schema 与 6 张表。

## 1. schema 划分

| schema | 职责 | 表 |
|---|---|---|
| `monitoring` | 监控源、资产映射、状态快照、告警 | `monitor_sources`、`asset_mappings`、`status_snapshots`、`alerts` |
| `itsm` | 工单与事件记录 | `work_orders`、`incidents` |

## 2. 约束与业务规则

### 监控源 `monitoring.monitor_sources`

- `code` 全局唯一；
- `source_type` 取值 `ZABBIX` / `LIBRENMS` / `SNMP` / `MANUAL`；种子内置 `MANUAL` 人工上报通道；
- `status` 为 `ACTIVE` / `DISABLED`，停用后不再出现在下拉选项。

### 资产映射 `monitoring.asset_mappings`

- `(source_id, external_id)` 唯一：同一监控源的外部对象只能绑定一次；
- `(asset_id, source_id)` 唯一：同一资产在同一监控源下只能有一条映射；
- 资产或监控源删除时级联删除映射。

### 状态快照 `monitoring.status_snapshots`

- 只追加不改写，用于追溯设备在线情况；
- `state` 取值 `ONLINE` / `OFFLINE` / `UNKNOWN`，`latency_ms` 非负；
- 建立 `(asset_id, checked_at)` 复合索引，支撑按资产取最近状态；
- 总览接口对每个资产只取 `checked_at` 最新的一条快照统计在线/离线/未知，其余计入未采集。

### 告警 `monitoring.alerts`

- `(source_id, external_id)` 唯一，重复上报按该键幂等更新；
- `severity` 取值 `CRITICAL` / `HIGH` / `MEDIUM` / `LOW` / `INFO`；
- `status` 状态机：`OPEN → ACKNOWLEDGED → RESOLVED → CLOSED`，其中 `OPEN` 也可直接解决；
- 已解决或关闭的告警再次上报时自动重新打开为 `OPEN`，并清空确认与解决时间；
- 确认与解决分别记录确认人、确认时间与解决时间。

### 工单 `itsm.work_orders`

- `code` 全局唯一，未指定时服务端按 `WO-日期-随机后缀` 生成；
- `alert_id` 唯一：一个告警只允许转一次工单；
- `work_order_type` 取值 `FAULT` / `MAINTENANCE` / `SERVICE_REQUEST` / `INSPECTION`；
- `priority` 取值 `LOW` / `MEDIUM` / `HIGH` / `URGENT`；
- 状态机：

```
OPEN → ASSIGNED → IN_PROGRESS → PENDING_VERIFY → CLOSED
OPEN / ASSIGNED → CANCELLED
```

- 指派到 `ASSIGNED` 必须有处理人，关闭必须有 `resolution` 并写入 `closed_at`；
- 已关闭或已取消的工单不可修改基础信息。

### 事件 `itsm.incidents`

- `alert_id` 唯一：一个告警最多生成一条事件；
- 告警转工单时同步创建事件，记录影响范围，根因与状态可后续维护；
- 告警或工单删除时事件保留，外键置空。
