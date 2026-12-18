# 智能辅助与 GIS API（P5）

基础路径：`/api/v1`。智能辅助为只读分析能力，不提供设备控制接口。

## 1. 权限与安全

| 操作 | 允许角色 |
|---|---|
| 查询建议、建议统计、GIS 总览 | 任意已登录用户 |
| 运行规则引擎生成建议 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER`、`OPS` |
| 确认/忽略建议 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`OPS` |

规则引擎只读取监控、库存与工单数据，写入范围仅限 `ai.insight_recommendations` 与审计日志。

## 2. 智能辅助

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/ai/recommendations` | 分页；支持 `keyword`、`status`、`category`、`severity`、`asset_id` |
| POST | `/ai/recommendations/generate` | 运行全部规则，返回新增/更新/自动解决数量 |
| GET | `/ai/recommendations/summary` | 总数、待处理数与按状态/分类/级别统计 |
| PATCH | `/ai/recommendations/{id}` | 人工处置，请求体 `{"status": "ACKNOWLEDGED"}` 或 `{"status": "DISMISSED"}` |

生成响应：

```json
{
  "active": 4,
  "created": 1,
  "updated": 3,
  "resolved": 0,
  "generated_at": "2026-12-18T13:01:47.881036+00:00"
}
```

建议对象包含 `rule_code`、`category`、`severity`、`title`、`summary`、`evidence`、`status` 等字段。人工处置非法状态迁移返回 409。

## 3. GIS 与运行大屏

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/gis/overview` | 站点坐标与运维指标总览 |

响应结构：

```json
{
  "summary": {
    "sites": 3,
    "mapped_sites": 3,
    "assets": 3,
    "online": 2,
    "offline": 1,
    "unknown": 0,
    "no_data": 0,
    "open_alerts": 0,
    "open_work_orders": 0,
    "low_stock_parts": 3,
    "new_recommendations": 4
  },
  "sites": [
    {
      "id": "uuid",
      "code": "TJ-DEMO-01",
      "name": "鞍山道与南京路交口",
      "longitude": 117.201,
      "latitude": 39.121,
      "asset_count": 1,
      "offline_count": 0,
      "open_alerts": 0,
      "open_work_orders": 0
    }
  ],
  "updated_at": "2026-12-18T13:02:00+00:00"
}
```

站点字段同时包含 `online_count`、`unknown_count`、`no_data_count` 与 `address`。前端 `/screen` 页面基于该接口绘制点位示意，`/ai-insights` 页面消费建议接口。
