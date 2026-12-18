# 资产主数据模型（P1）

P1 在 `asset_ops` 库中新增 `org`、`site`、`asset` 三个独立 schema，承载资产主数据。既有 `public` 下的 IPAM 表保持不动，旧数据在 P2/P3 分批迁移。

## 1. schema 划分

| schema | 职责 | 表 |
|---|---|---|
| `org` | 组织与行政区域 | `organizations`、`regions` |
| `site` | 路口与承载位置 | `sites`、`rooms`、`racks` |
| `asset` | 资产目录与台账 | `asset_categories`、`device_models`、`assets`、`asset_lifecycle_events`、`asset_assignments` |

迁移脚本：

- `0003_asset_master`：建 schema 与 10 张表；
- `0004_asset_audit_ops`：扩展 `audit_logs.operation_type`，支持 `TRANSITION` / `ASSIGN` / `RETURN`。

约束与索引命名统一由 `app.db.NAMING_CONVENTION` 生成，迁移中只写语义名，例如 `name="status"` 最终落库为 `ck_sites_status`。

## 2. 关键字段

### org.organizations

- `code` 全局唯一；`parent_id` 自引用形成组织树；
- `org_type` 取值 `GOV` / `COMPANY` / `DEPARTMENT`；`status` 取值 `ACTIVE` / `DISABLED`。

### org.regions

- `code` 全局唯一；`level` 限制 1–5；
- `organization_id` 指向所属组织，`parent_id` 自引用形成区域树。

### site.sites

- `code` 全局唯一；`status` 取值 `PLANNING` / `ACTIVE` / `SUSPENDED` / `DISABLED`；
- `longitude` / `latitude` 为 `numeric(10,6)` 数值列并带范围约束；
- 本阶段不建 PostGIS `geom` 列，几何列与 GiST 索引在 P5 GIS 阶段由经纬度回填。

### site.rooms / site.racks

- 机房在路口内唯一：`uq_site_rooms_site_id_room_code`；
- 机柜在机房内唯一：`uq_site_racks_room_id_rack_code`；`u_height` 限制 1–60；
- 机房、机柜随路口级联删除（`ON DELETE CASCADE`）。

### asset.asset_categories / asset.device_models

- 分类 `code` 唯一，`parent_id` 支持子类；
- 型号以 `vendor + model` 唯一，分类被删除时置空。

### asset.assets

- `asset_no` 全局唯一，是资产对外的业务主键；
- `category_id` / `model_id` / `site_id` / `room_id` / `rack_id` / `organization_id` 均为可空外键，引用对象删除时置空；
- `status` 只允许状态机定义的值，默认 `DRAFT`。

### asset.asset_lifecycle_events

- `event_type` 取值 `CREATE` / `UPDATE` / `TRANSITION` / `ASSIGN` / `RETURN`；
- 记录迁移前后状态、操作人与原因，随资产级联删除。

### asset.asset_assignments

- 同一资产同一时间只允许一条 `ACTIVE` 领用记录（服务层校验）；
- 归还时置为 `RETURNED` 并写入 `returned_at`。

## 3. 资产状态机

```
DRAFT → REGISTERED → IN_STOCK → ASSIGNED → INSTALLING → ACTIVE → MAINTENANCE → RETIRED → DISPOSED
```

允许的迁移由 `app/models/asset.py` 的 `ASSET_TRANSITIONS` 定义：

| 当前状态 | 允许迁移到 |
|---|---|
| DRAFT | REGISTERED |
| REGISTERED | IN_STOCK、DISPOSED |
| IN_STOCK | ASSIGNED、INSTALLING、RETIRED |
| ASSIGNED | INSTALLING、IN_STOCK、RETIRED |
| INSTALLING | ACTIVE、RETIRED |
| ACTIVE | MAINTENANCE、RETIRED |
| MAINTENANCE | ACTIVE、RETIRED |
| RETIRED | DISPOSED |
| DISPOSED | — |

约束：

- 状态不能通过普通更新接口修改，只能调用状态迁移接口；
- 迁移必须填写原因，并校验是否命中允许集合；
- 迁移到 `ACTIVE` 时若 `installed_at` 为空则自动补当前时间；
- 每次迁移写入 `asset_lifecycle_events` 与 `audit_logs`。

## 4. 审计

资产相关写操作全部落审计：

| 业务类型 | 操作类型 |
|---|---|
| `org.organization` / `org.region` | CREATE / UPDATE |
| `site.site` / `site.room` / `site.rack` | CREATE / UPDATE |
| `asset.category` / `asset.device_model` | CREATE / UPDATE |
| `asset.asset` | CREATE / UPDATE / TRANSITION / ASSIGN / RETURN |

审计与业务写入在同一事务内提交，失败一起回滚。
