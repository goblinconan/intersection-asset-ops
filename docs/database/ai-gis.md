# 智能辅助与 GIS 模型（P5）

P5 新增 `ai` schema 的建议表，并在既有站点经纬度基础上提供 GIS 总览。迁移脚本 `0009_ai_insights`。

安全边界：智能辅助只读分析现有数据，**不包含设备控制、自动执行或写入其他业务表的入口**；建议由规则引擎生成，可解释、可追溯。

## 1. 建议表 `ai.insight_recommendations`

| 字段 | 说明 |
|---|---|
| `rule_code` | 规则编码：`OFFLINE_ASSET`、`UNRESOLVED_ALERT`、`LOW_STOCK_PART`、`OVERDUE_WORK_ORDER` |
| `dedup_key` | 业务对象 ID，与规则编码组成唯一键 |
| `category` | `ALERT` / `DEVICE` / `INVENTORY` / `WORK_ORDER` |
| `severity` | `CRITICAL` / `HIGH` / `MEDIUM` / `LOW` |
| `title` / `summary` | 面向运维的建议标题与说明 |
| `evidence` | JSONB，保留资产编号、告警号、库存数量、截止时间等证据 |
| `asset_id` | 可关联资产，资产删除时置空 |
| `status` | `NEW` / `ACKNOWLEDGED` / `DISMISSED` / `RESOLVED` |
| `handled_by` / `handled_at` | 人工处置人或规则引擎自动解决标记 |
| `generated_at` | 最近一次命中时间 |

约束与规则：

- `(rule_code, dedup_key)` 唯一，重复生成只更新证据与时间，不重复堆积；
- 人工处置：`NEW → ACKNOWLEDGED / DISMISSED`，`ACKNOWLEDGED → DISMISSED`；
- 已忽略的建议不会因再次命中而重新打扰；
- 已解决的业务问题再次命中时，建议从 `RESOLVED` 重新打开为 `NEW`；
- 问题消失后（离线恢复、告警解决、补货达标、工单关闭）由规则引擎自动置为 `RESOLVED`。

## 2. 规则说明

| 规则 | 数据来源 | 判定 | 级别 |
|---|---|---|---|
| `OFFLINE_ASSET` | `monitoring.status_snapshots` 最近一条 | 状态为 `OFFLINE` | HIGH |
| `UNRESOLVED_ALERT` | `monitoring.alerts` | 状态 `OPEN`/`ACKNOWLEDGED` 且级别 `CRITICAL`/`HIGH` | 沿用告警级别 |
| `LOW_STOCK_PART` | `inventory.stock_items` 汇总 | 总库存低于 `min_stock` | MEDIUM |
| `OVERDUE_WORK_ORDER` | `itsm.work_orders` | 超过 `due_at` 且未关闭/取消 | URGENT 为 HIGH，其余 MEDIUM |

每条规则单次最多生成 100 条，避免异常数据刷屏。

## 3. GIS 总览

P5 不引入 PostGIS，直接使用 `site.sites.longitude/latitude` 数值列：

- `/gis/overview` 聚合站点、资产在线分布、未处理告警、未闭环工单、缺货备件与待处理建议；
- 返回每个站点的资产数、在线/离线/未知/未采集数、告警与工单压力；
- 前端使用归一化坐标绘制点位示意图，点位大小表示资产数量，颜色表示离线或告警状态；
- 未标注经纬度的站点计入 `mapped_sites` 之外的统计，并在页面提示补充坐标。
