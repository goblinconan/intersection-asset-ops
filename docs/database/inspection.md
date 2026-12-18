# 现场巡检数据模型（P6）

P6 新增 `inspection` schema 与 3 张表（迁移 `0010_inspection`），支撑移动端现场巡检登记与异常转工单。巡检只记录现场判定结果，不包含任何设备控制或自动执行字段。

## 表结构

### `inspection.inspection_plans` 巡检计划

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid | 主键，`gen_random_uuid()` 兜底 |
| code | varchar(50) | 计划编码，全局唯一 |
| name | varchar(200) | 计划名称 |
| description | text | 计划说明 |
| scope_type | varchar(20) | `GENERAL` / `SITE` / `ASSET` |
| site_id | uuid | 关联站点，`site.sites`，删除置空 |
| asset_id | uuid | 关联资产，`asset.assets`，删除置空 |
| interval_days | int | 巡检周期天数，1–365 |
| checklist | jsonb | 检查项清单 `[{key,label,required}]` |
| enabled | boolean | 是否启用，停用后不可创建任务 |
| created_at / updated_at | timestamptz | 创建与更新时间 |

约束：`code` 唯一；`scope_type` 取值受检；`interval_days BETWEEN 1 AND 365`。检查项键在计划内唯一，由请求模型校验。

### `inspection.inspection_tasks` 巡检任务

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid | 主键 |
| code | varchar(40) | 任务编码 `INS-日期-随机后缀`，全局唯一 |
| plan_id | uuid | 来源计划，`inspection.inspection_plans`，删除置空 |
| title | varchar(300) | 任务标题，缺省为「计划名-日期」 |
| description | text | 任务说明 |
| site_id / asset_id | uuid | 巡检对象，删除置空 |
| assignee | varchar(100) | 现场处理人 |
| status | varchar(20) | `PLANNED` / `IN_PROGRESS` / `COMPLETED` / `CANCELLED` |
| result | varchar(20) | `NORMAL` / `ABNORMAL`，提交后回填 |
| due_at | timestamptz | 截止时间 |
| started_at / completed_at | timestamptz | 开始与完成时间 |
| summary | text | 巡检结论 |
| work_order_id | uuid | 异常转工单，`itsm.work_orders`，删除置空 |
| created_by | varchar(100) | 创建人（登录账号） |
| created_at / updated_at | timestamptz | 创建与更新时间 |

约束：`code` 唯一；`status`、`result` 取值受检；状态、处理人、计划、站点、资产、工单均建索引。

### `inspection.inspection_items` 巡检检查项

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid | 主键 |
| task_id | uuid | 所属任务，级联删除 |
| item_key | varchar(50) | 检查项键，任务内唯一 |
| label | varchar(200) | 检查项文案 |
| sort_order | int | 展示顺序，沿用计划清单顺序 |
| required | boolean | 是否必填 |
| result | varchar(20) | `PENDING` / `OK` / `ABNORMAL` / `SKIPPED` |
| remark | text | 异常说明 |
| created_at / updated_at | timestamptz | 创建与更新时间 |

约束：`(task_id, item_key)` 唯一；`result` 取值受检。

## 状态机

```
PLANNED ──开始──> IN_PROGRESS ──提交──> COMPLETED
   │                  │
   └──────取消────────┴────> CANCELLED
```

- 仅 `PLANNED` 可开始，仅 `IN_PROGRESS` 可提交；
- `PLANNED` / `IN_PROGRESS` 可取消，取消原因写入审计；
- 提交时必填检查项必须全部判定，选填项未判定自动记 `SKIPPED`；
- 存在任一 `ABNORMAL` 检查项时任务结果为 `ABNORMAL`，否则为 `NORMAL`；
- 仅 `ABNORMAL` 任务允许转工单，一个任务最多关联一张工单。

## 安全边界

- 巡检只登记现场结果，不提供设备控制、远程操作或自动执行入口；
- 计划与任务创建需规划角色，开始/提交/取消需运维角色，读取需登录；
- 开始、提交、取消与计划变更全部写入审计日志（`inspection.plan` / `inspection.task`）；
- 异常转工单复用 `itsm.work_orders` 的工单状态机，转单动作同样落审计。
