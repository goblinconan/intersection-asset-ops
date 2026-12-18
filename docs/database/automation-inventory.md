# 自动化与备件库存模型（P4）

P4 新增 `automation` 与 `inventory` 两个 schema，承接自动化执行的申请审批闭环与备件库存台账。迁移脚本 `0008_automation_inventory` 建 schema 与 6 张表。

平台安全约束：**不直接控制设备**。自动化执行只记录申请、审批、执行开始与结果，实际动作由运维人员在变更窗口内完成并回填。

## 1. schema 划分

| schema | 职责 | 表 |
|---|---|---|
| `automation` | 自动化模板与执行申请 | `automation_templates`、`automation_executions` |
| `inventory` | 仓库、备件、库存与流水 | `warehouses`、`spare_parts`、`stock_items`、`stock_movements` |

## 2. 自动化

### 模板 `automation.automation_templates`

- `code` 全局唯一；
- `action_type` 取值 `CONFIG_PUSH` / `SCRIPT` / `PATCH_UPGRADE` / `HEALTH_CHECK`；
- `risk_level` 取值 `LOW` / `MEDIUM` / `HIGH`，供审批人评估；
- `target_scope` 描述适用范围，`content` 保存脚本或参数说明；
- 停用模板不允许发起新的执行申请。

### 执行申请 `automation.automation_executions`

- `code` 全局唯一，服务端按 `AE-日期-随机后缀` 生成；
- `parameters` 使用 JSONB 保存执行参数快照；
- 状态机：

```
PENDING_APPROVAL → APPROVED / REJECTED / CANCELLED
APPROVED         → RUNNING / CANCELLED
RUNNING          → SUCCEEDED / FAILED
```

- 审批通过记录审批人与审批时间；驳回原因写入 `result`；
- 只有 `APPROVED` 允许登记开始，只有 `RUNNING` 允许登记结果；
- 失败结果必须填写原因；
- 所有状态变化写入审计日志，操作类型为 `TRANSITION`。

## 3. 备件库存

### 仓库 `inventory.warehouses`

- `code` 唯一，可关联站点 `site.sites`；
- 停用仓库不允许继续出入库；
- 种子内置 `MAIN` 备件总仓。

### 备件目录 `inventory.spare_parts`

- `code` 唯一，包含分类、规格、单位与安全库存 `min_stock`；
- 总库存由 `stock_items` 汇总，低于安全库存标记为缺货；
- 种子内置光模块、电源模块与六类网线三类常用备件。

### 库存 `inventory.stock_items`

- `(part_id, warehouse_id)` 唯一，记录当前数量与库位；
- `quantity >= 0`，出库不足时由服务层拒绝；
- 首次入库自动创建库存行。

### 流水 `inventory.stock_movements`

- `movement_type` 取值 `INBOUND` / `OUTBOUND` / `ADJUST`；
- 每条流水记录 `before_quantity` 与 `after_quantity`，`quantity` 为本次变动量（正数）；
- 盘点调整将目标数量写入 `after_quantity`；
- 可关联 `itsm.work_orders` 核算故障处理消耗；
- 出入库与盘点均需 `OPS` 类角色，并写入审计日志。
