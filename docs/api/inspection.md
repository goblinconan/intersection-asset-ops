# 现场巡检 API（P6）

路由前缀 `/api/v1/inspection`，读取接口需登录，写入按角色隔离：

| 操作 | 角色 |
|---|---|
| 查询计划与任务 | 任意登录用户 |
| 新建/更新计划 | `SUPER_ADMIN` / `SYSTEM_ADMIN` / `PLANNER` |
| 创建任务 | `SUPER_ADMIN` / `SYSTEM_ADMIN` / `PLANNER` |
| 开始 / 提交 / 取消任务 | `SUPER_ADMIN` / `SYSTEM_ADMIN` / `OPS` |

错误结构统一为 `{error:{code,message,details,request_id}}`：不存在返回 404，编码冲突或计划停用返回 409，状态迁移与必填检查项校验失败返回 422。

## 巡检计划

### `GET /inspection/plans`

分页查询计划，支持 `keyword`（编码/名称）、`enabled`、`scope_type`、`page`、`page_size`。

### `POST /inspection/plans`

```json
{
  "code": "PLAN-SITE-MONTHLY",
  "name": "路口设备月度巡检",
  "description": "覆盖机柜、网络、视频与供电",
  "scope_type": "SITE",
  "site_id": "可选，站点 UUID",
  "asset_id": "可选，资产 UUID",
  "interval_days": 30,
  "checklist": [
    {"key": "CABINET", "label": "机柜与线缆", "required": true},
    {"key": "ENV", "label": "环境卫生", "required": false}
  ],
  "enabled": true
}
```

`code` 缺省时服务端生成 `PLAN-日期-随机后缀`；检查项键重复直接 422。

### `PATCH /inspection/plans/{plan_id}`

仅提交需要变更的字段；`name`、`interval_days`、`checklist`、`enabled` 不允许置空。

### `GET /inspection/plans/{plan_id}`

返回计划详情，含站点/资产编码与名称、检查项清单。

## 巡检任务

### `GET /inspection/tasks`

分页查询，支持 `status`、`assignee`、`mine`（仅本人）、`plan_id`、`site_id`、`asset_id`、`keyword`、`page`、`page_size`。

列表项包含 `plan_name`、`site_name`、`asset_no`、`work_order_code` 等关联展示字段，不含检查项明细。

### `POST /inspection/tasks`

```json
{
  "plan_id": "计划 UUID",
  "title": "可选，缺省为「计划名-日期」",
  "description": "可选",
  "assignee": "ops",
  "due_at": "2026-12-31T10:00:00Z"
}
```

检查项按计划清单实例化，初始结果全部为 `PENDING`。

### `GET /inspection/tasks/{task_id}`

返回任务详情与 `items`，检查项按计划清单顺序排列。

### `POST /inspection/tasks/{task_id}/start`

```json
{"assignee": "ops"}
```

仅 `PLANNED` 可开始；`assignee` 为空时保留原处理人。

### `POST /inspection/tasks/{task_id}/complete`

```json
{
  "items": [
    {"item_key": "CABINET", "result": "OK"},
    {"item_key": "POWER", "result": "ABNORMAL", "remark": "UPS 电池告警"}
  ],
  "summary": "发现 UPS 电池异常",
  "create_work_order": true,
  "work_order_title": "可选，默认「巡检异常：任务标题」",
  "priority": "HIGH"
}
```

- 仅 `IN_PROGRESS` 可提交；
- 必填检查项缺失时返回 422，`details.missing_items` 列出缺失键；
- 未提交的选填项自动记 `SKIPPED`；
- `create_work_order=true` 且存在异常项时，创建 `INSPECTION` 类型工单并回填 `work_order_id` / `work_order_code`；
- 无异常却要求转工单返回 422。

### `POST /inspection/tasks/{task_id}/cancel`

```json
{"reason": "计划调整"}
```

仅 `PLANNED` / `IN_PROGRESS` 可取消，原因写入审计。

### `GET /inspection/tasks/summary`

返回 `total`、`by_status`、`abnormal`、`pending`、`overdue`，供移动端首页与看板使用。

## 移动端对接

- Android 客户端通过 Keycloak `iao-android` 登录，Bearer 令牌访问上述接口；
- 巡检列表默认展示全部任务，可按状态筛选；
- 巡检详情页逐项判定「正常 / 异常 / 跳过」，异常建议填写说明；
- 存在异常时提交自动勾选转工单，工单在「工单」页继续指派、处理与关闭；
- 所有写操作直接调用后端，不在本地保存业务状态。
