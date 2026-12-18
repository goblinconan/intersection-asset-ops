# 监控、告警与工单 API（P3）

基础路径：`/api/v1`，错误结构与分页约定同 P0/P1/P2。

## 1. 权限

| 操作 | 允许角色 |
|---|---|
| 查询（GET） | 任意已登录用户 |
| 监控源、资产映射维护 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER` |
| 状态快照上报、告警上报/确认/解决/转工单 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`OPS` |
| 工单新建与基础信息更新 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER` |
| 工单状态流转 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`OPS` |

## 2. 监控源

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/monitoring/sources` | 分页；支持 `keyword`、`status`、`source_type`，返回映射数与告警数 |
| POST | `/monitoring/sources` | 新建；编码重复返回 409 |
| GET | `/monitoring/sources/options` | 启用状态监控源下拉 |
| GET | `/monitoring/sources/{id}` | 详情，含映射/快照/告警计数 |
| PATCH | `/monitoring/sources/{id}` | 更新名称、接入地址、状态、说明 |

## 3. 资产映射

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/monitoring/mappings` | 分页；支持 `keyword`、`asset_id`、`source_id`、`status` |
| POST | `/monitoring/mappings` | 新建；外部对象重复或资产重复映射返回 409 |
| PATCH | `/monitoring/mappings/{id}` | 更新状态与说明 |

## 4. 状态快照与总览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/monitoring/snapshots` | 分页；支持 `asset_id`、`source_id`、`state` |
| POST | `/monitoring/snapshots` | 上报一次状态；`checked_at` 缺省为服务器时间 |
| GET | `/monitoring/summary` | 监控源、映射、快照、未处理告警与设备在线分布 |

上报请求体：

```json
{
  "asset_id": "uuid",
  "source_id": "uuid",
  "state": "ONLINE",
  "latency_ms": 12,
  "message": "探测正常"
}
```

`summary.devices` 返回 `ONLINE` / `OFFLINE` / `UNKNOWN` / `NO_DATA` / `total`，每个资产只按最近一次快照计数。

## 5. 告警

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/alerts` | 分页；支持 `keyword`、`status`、`severity`、`asset_id`、`source_id` |
| POST | `/alerts` | 按 `(source_id, external_id)` 幂等上报，返回 `{created, alert}` |
| GET | `/alerts/summary` | 按状态与严重级别统计，含未处理数 |
| GET | `/alerts/{id}` | 详情，含关联工单号与事件 ID |
| POST | `/alerts/{id}/acknowledge` | 确认告警；非 `OPEN` 返回 409 |
| POST | `/alerts/{id}/resolve` | 解决告警，可携带 `note`；已解决/关闭返回 409 |
| POST | `/alerts/{id}/work-order` | 转工单并生成事件，告警置为已确认；重复转单返回 409 |

转工单请求体：

```json
{
  "work_order_type": "FAULT",
  "priority": "URGENT",
  "title": "交换机端口中断",
  "assignee": "ops-1",
  "due_at": "2026-12-19T09:00:00+08:00"
}
```

`title` 缺省沿用告警标题，`description` 缺省沿用告警详情；响应同时返回告警与工单详情。

## 6. 工单

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/work-orders` | 分页；支持 `keyword`、`status`、`priority`、`work_order_type`、`asset_id`、`assignee` |
| POST | `/work-orders` | 新建；编码重复或告警已转单返回 409 |
| GET | `/work-orders/summary` | 总数、按状态/优先级统计与逾期数 |
| GET | `/work-orders/{id}` | 详情，含 `incidents` |
| PATCH | `/work-orders/{id}` | 更新标题、说明、优先级、处理人、截止时间；已关闭/取消返回 409 |
| POST | `/work-orders/{id}/transitions` | 状态流转；非法迁移、缺少处理人或处理结果返回 422 |

流转请求体：

```json
{"status": "CLOSED", "resolution": "更换光模块后恢复", "note": "现场处理"}
```

允许迁移：`OPEN → ASSIGNED/CANCELLED`、`ASSIGNED → IN_PROGRESS/CANCELLED`、`IN_PROGRESS → PENDING_VERIFY`、`PENDING_VERIFY → CLOSED`。指派时必须提供 `assignee`，关闭时必须提供 `resolution`。
