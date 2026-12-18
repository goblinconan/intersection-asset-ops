# 网络资源与拓扑 API（P2）

基础路径：`/api/v1`，错误结构与分页约定同 P0/P1。

## 1. 权限

| 操作 | 允许角色 |
|---|---|
| 查询（GET） | 任意已登录用户 |
| 网络域/地址池/VLAN/网段/IP 新建与更新 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER` |
| IP 绑定与解绑 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`OPS` |
| 接口与链路维护 | `SUPER_ADMIN`、`SYSTEM_ADMIN`、`PLANNER` |

## 2. 网络域

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/ipam/domains` | 分页；支持 `keyword`、`status` |
| POST | `/ipam/domains` | 新建；编码重复返回 409 |
| PATCH | `/ipam/domains/{id}` | 更新名称、状态、说明 |
| GET | `/ipam/domains/options` | 启用状态网络域下拉 |
| GET | `/ipam/summary` | 网络域/地址池/VLAN/网段/IP 数量总览 |

## 3. 地址池

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/ipam/pools` | 分页；支持 `keyword`、`network_domain_id`、`status` |
| POST | `/ipam/pools` | 新建；同网络域 CIDR 重叠返回 409，掩码非法返回 422 |
| GET | `/ipam/pools/options` | 地址池下拉，可按网络域过滤 |
| GET | `/ipam/pools/{id}` | 地址池详情（含网段数） |
| PATCH | `/ipam/pools/{id}` | 更新名称/状态/说明；CIDR 不可改 |

## 4. VLAN

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/ipam/vlans` | 分页；支持 `keyword`、`network_domain_id`、`status`、`vlan_id` |
| POST | `/ipam/vlans` | 新建；同网络域 VLAN ID 重复返回 409 |
| GET | `/ipam/vlans/options` | VLAN 下拉 |
| PATCH | `/ipam/vlans/{id}` | 更新；锁定 VLAN 变更状态返回 409 |

## 5. 网段

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/ipam/prefixes` | 分页；支持 `keyword`、`pool_id`、`site_id`、`vlan_id`、`role`、`status` |
| POST | `/ipam/prefixes` | 新建；跨池返回 422，重叠返回 409，同池同角色同序号返回 409 |
| GET | `/ipam/prefixes/options` | 网段下拉，可按地址池/路口过滤 |
| GET | `/ipam/prefixes/summary` | 按状态/角色/IP 状态统计 |
| GET | `/ipam/prefixes/{id}` | 详情，含 `capacity`：`usable/assigned/reserved/available/usage_percent` |
| PATCH | `/ipam/prefixes/{id}` | 更新网关、VLAN、路口、状态等 |

## 6. IP 地址与绑定

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/ipam/addresses` | 分页；支持 `keyword`、`prefix_id`、`status` |
| POST | `/ipam/addresses` | 登记 IP；越界返回 422，重复返回 409，网络/广播地址返回 422 |
| GET | `/ipam/addresses/{id}` | 详情，含 `bindings` 与 `history` |
| PATCH | `/ipam/addresses/{id}` | 更新状态/说明；存在有效绑定时改状态返回 409 |
| POST | `/ipam/addresses/{id}/bind` | 绑定资产；已绑定返回 409，接口不属于资产返回 422 |
| POST | `/ipam/addresses/{id}/release` | 解绑；无有效绑定返回 409 |

绑定请求体：

```json
{"asset_id": "uuid", "interface_id": "uuid", "note": "上架绑定"}
```

绑定成功后 IP 状态变为 `ASSIGNED` 并写入 `ip_history`；解绑后变为 `RELEASED`，历史保留。

## 7. 拓扑

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/topology/interfaces` | 分页；支持 `asset_id`、`keyword`、`status` |
| POST | `/topology/interfaces` | 新建；同资产接口名重复返回 409 |
| GET | `/topology/interfaces/options` | 接口下拉 |
| PATCH | `/topology/interfaces/{id}` | 更新接口 |
| GET | `/topology/links` | 分页；支持 `status`、`keyword` |
| POST | `/topology/links` | 新建链路；自连返回 422，重复或接口已占用返回 409 |
| PATCH | `/topology/links/{id}` | 更新链路状态 |
| GET | `/topology/graph` | 拓扑图数据 `{nodes, edges}`，可按 `site_id` 过滤 |

`/topology/graph` 的节点为资产，边为链路，包含两端接口名，可直接用于前端绘图。
