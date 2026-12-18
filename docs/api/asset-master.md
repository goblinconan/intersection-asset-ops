# 资产主数据 API（P1）

基础路径：`/api/v1`。所有接口返回统一错误结构：

```json
{"error": {"code": "CONFLICT", "message": "资产编号已存在", "details": {"asset_no": "AS-0001"}, "request_id": "..."}}
```

分页参数统一为 `page`（默认 1）与 `page_size`（默认 20），响应结构为 `{items, total, page, page_size}`。

## 1. 权限

| 操作 | 允许角色 |
|---|---|
| 查询（GET） | 任意已登录用户 |
| 主数据新建/更新（POST/PATCH） | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER` |
| 资产状态迁移、领用、归还 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`OPS` |

越权返回 `403 FORBIDDEN`。

## 2. 组织与区域

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/orgs/organizations` | 组织分页；支持 `keyword`、`status`、`org_type` |
| POST | `/orgs/organizations` | 新建组织；`code` 重复返回 409 |
| PATCH | `/orgs/organizations/{id}` | 更新组织名称、上级、类型、状态、说明 |
| GET | `/orgs/regions` | 区域分页；支持 `keyword`、`organization_id`、`status` |
| POST | `/orgs/regions` | 新建区域；上级或组织不存在返回 404 |
| PATCH | `/orgs/regions/{id}` | 更新区域 |
| GET | `/orgs/options` | 返回 `{organizations, regions}` 下拉数据（仅启用项） |
| GET | `/orgs/summary` | 组织/区域数量与类型分布 |

## 3. 路口与位置

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/sites` | 路口分页；支持 `keyword`、`region_id`、`organization_id`、`status` |
| POST | `/sites` | 新建路口；`code` 重复返回 409 |
| GET | `/sites/options` | 规划中/已启用路口下拉 |
| GET | `/sites/{id}` | 路口详情，含机房、机柜、资产状态分布 |
| PATCH | `/sites/{id}` | 更新路口基础信息 |
| GET | `/sites/{id}/rooms` | 机房列表（含机柜） |
| POST | `/sites/{id}/rooms` | 新建机房；同路口 `room_code` 重复返回 409 |
| PATCH | `/sites/{id}/rooms/{room_id}` | 更新机房 |
| POST | `/sites/{id}/rooms/{room_id}/racks` | 新建机柜；同机房 `rack_code` 重复返回 409 |
| PATCH | `/sites/{id}/rooms/{room_id}/racks/{rack_id}` | 更新机柜 |

## 4. 设备分类与型号

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/models/categories` | 分类分页；支持 `keyword`，返回型号数与资产数 |
| POST | `/models/categories` | 新建分类；`code` 重复返回 409 |
| PATCH | `/models/categories/{id}` | 更新分类 |
| GET | `/models` | 型号分页；支持 `keyword`、`category_id` |
| POST | `/models` | 新建型号；`vendor + model` 重复返回 409 |
| PATCH | `/models/{id}` | 更新型号 |
| GET | `/models/options` | 返回 `{categories, models}` 下拉数据 |

## 5. 资产台账

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/assets` | 资产分页；支持 `keyword`、`site_id`、`category_id`、`model_id`、`organization_id`、`status` |
| POST | `/assets` | 新建资产，初始状态固定为 `DRAFT` |
| GET | `/assets/options` | 资产下拉；支持 `status` 过滤 |
| GET | `/assets/summary` | 资产总数、状态分布、分类分布 |
| GET | `/assets/{id}` | 详情，含 `allowed_transitions`、生命周期事件、领用记录 |
| PATCH | `/assets/{id}` | 更新资产基础信息（不含编号与状态） |
| POST | `/assets/{id}/transitions` | 状态迁移，请求体 `{to_status, reason}` |
| POST | `/assets/{id}/assign` | 领用，请求体 `{org_id, custodian, note}` |
| POST | `/assets/{id}/return` | 归还，请求体 `{note}` |

### 状态迁移示例

```http
POST /api/v1/assets/9f1c.../transitions
{"to_status": "REGISTERED", "reason": "验收入库"}
```

- 目标状态不在允许集合内返回 `422 VALIDATION_ERROR`，`details.allowed` 给出可选状态；
- 目标状态与当前一致同样返回 422；
- 迁移到 `ACTIVE` 时若 `installed_at` 为空自动补当前时间。

### 领用与归还

- 仅 `IN_STOCK` 资产可领用，领用后状态变为 `ASSIGNED` 并生成 `ACTIVE` 领用记录；
- 仅 `ASSIGNED` 资产可归还，归还后状态回到 `IN_STOCK`，领用记录置为 `RETURNED`；
- 状态或领用记录不满足条件时返回 `422`。

## 6. 审计

资产相关写操作写入 `audit_logs`：

- `business_type` 取 `org.organization`、`org.region`、`site.site`、`site.room`、`site.rack`、`asset.category`、`asset.device_model`、`asset.asset`；
- `operation_type` 取 `CREATE`、`UPDATE`、`TRANSITION`、`ASSIGN`、`RETURN`；
- 同时写入 `asset_lifecycle_events`，保证单资产维度的完整追溯。
