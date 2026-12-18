# 自动化与备件库存 API（P4）

基础路径：`/api/v1`，错误结构与分页约定同前序阶段。

## 1. 权限

| 操作 | 允许角色 |
|---|---|
| 查询（GET） | 任意已登录用户 |
| 自动化模板维护 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER` |
| 提交/取消执行申请 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER`、`OPS` |
| 审批通过/驳回 | `SUPER_ADMIN`、`APPROVER` |
| 登记执行开始与结果 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`OPS` |
| 仓库、备件目录维护 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER` |
| 出入库与盘点 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`OPS` |

## 2. 自动化模板

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/automation/templates` | 分页；支持 `keyword`、`status`、`action_type`、`risk_level` |
| POST | `/automation/templates` | 新建；编码重复返回 409 |
| GET | `/automation/templates/options` | 启用模板下拉 |
| GET | `/automation/templates/{id}` | 详情，含执行次数 |
| PATCH | `/automation/templates/{id}` | 更新名称、风险、范围、内容、状态 |

## 3. 自动化执行

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/automation/executions` | 分页；支持 `keyword`、`status`、`template_id`、`asset_id` |
| POST | `/automation/executions` | 提交申请，进入 `PENDING_APPROVAL` |
| GET | `/automation/executions/summary` | 总数、按状态统计与待审批数 |
| GET | `/automation/executions/{id}` | 详情 |
| POST | `/automation/executions/{id}/approve` | 审批通过，可携带 `note` |
| POST | `/automation/executions/{id}/reject` | 驳回，`note` 写入结果 |
| POST | `/automation/executions/{id}/cancel` | 取消未开始的申请 |
| POST | `/automation/executions/{id}/start` | 登记执行开始，`APPROVED → RUNNING` |
| POST | `/automation/executions/{id}/finish` | 登记结果，`RUNNING → SUCCEEDED/FAILED` |

提交申请：

```json
{
  "template_id": "uuid",
  "asset_id": "uuid",
  "title": "下发路口 VLAN 配置",
  "parameters": {"vlan_id": 120, "site": "TJ-001"}
}
```

登记结果：

```json
{"status": "FAILED", "result": "设备连接超时，已回滚"}
```

非法状态迁移返回 409（状态冲突）或 422（缺少必填处理信息）。

## 4. 仓库与备件

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/inventory/warehouses` | 分页；支持 `keyword`、`status`、`site_id` |
| POST | `/inventory/warehouses` | 新建；编码重复返回 409 |
| GET | `/inventory/warehouses/options` | 启用仓库下拉 |
| GET | `/inventory/warehouses/{id}` | 详情，含备件种类与库存总量 |
| PATCH | `/inventory/warehouses/{id}` | 更新名称、站点、负责人、状态 |
| GET | `/inventory/parts` | 分页；支持 `keyword`、`category`、`status`、`low_stock` |
| POST | `/inventory/parts` | 新建；编码重复返回 409 |
| GET | `/inventory/parts/options` | 启用备件下拉 |
| GET | `/inventory/parts/{id}` | 详情，含总库存与缺货标记 |
| PATCH | `/inventory/parts/{id}` | 更新名称、分类、规格、单位、安全库存、状态 |

## 5. 库存与流水

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/inventory/stock-items` | 分页；支持 `keyword`、`warehouse_id`、`part_id` |
| GET | `/inventory/movements` | 分页；支持 `keyword`、`part_id`、`warehouse_id`、`movement_type`、`work_order_id` |
| POST | `/inventory/stock/inbound` | 入库，返回变动前后数量 |
| POST | `/inventory/stock/outbound` | 出库；库存不足返回 409 |
| POST | `/inventory/stock/adjust` | 盘点调整，`quantity` 为目标库存 |
| GET | `/inventory/summary` | 备件数、仓库数、总库存、缺货数、今日出入库数 |

出入库请求体：

```json
{
  "part_id": "uuid",
  "warehouse_id": "uuid",
  "quantity": 5,
  "work_order_id": "uuid",
  "remark": "故障处理更换"
}
```

出库数量超过当前库存返回 409；盘点目标与当前库存一致返回 409。
