# 网络资源与拓扑模型（P2）

P2 新增 `ipam` 与 `topology` 两个 schema，并把旧 `public` 下的网络数据迁移到新 schema。旧表保留，迁移幂等可重跑。

## 1. schema 划分

| schema | 职责 | 表 |
|---|---|---|
| `ipam` | 网络域、地址池、VLAN、网段、IP 与绑定 | `network_domains`、`address_pools`、`vlans`、`prefixes`、`ip_addresses`、`ip_bindings`、`ip_history` |
| `topology` | 设备接口与链路 | `interfaces`、`links` |

迁移脚本：

- `0005_ipam_topology`：建 schema 与 9 张表；
- `0006_legacy_ipam_data`：旧数据迁移，逻辑位于 `app/services/migrations/legacy_ipam.py`。

## 2. 约束与业务规则

### 地址池 `ipam.address_pools`

- 同一网络域内 `code` 唯一；
- 同一网络域内 CIDR 不得重叠（GiST 排他约束 `ex_ipam_address_pools_cidr_overlap`，停用池不参与）；
- 掩码限制 `/8`–`/30`，仅支持 IPv4。

### VLAN `ipam.vlans`

- 同一网络域内 `vlan_id` 唯一，不同网络域可复用；
- `vlan_id` 限制 1–4094；
- `locked=true` 时禁止通过接口变更状态。

### 网段 `ipam.prefixes`

- 必须位于所属地址池 CIDR 内；
- 默认全局不得重叠（GiST 排他约束 `ex_ipam_prefixes_cidr_overlap`，停用网段不参与）；
- `role` 为 `PRIMARY` / `SUB`，`(pool_id, site_id, role, sequence)` 唯一；
- 网关必须位于网段内且不能是网络地址/广播地址；
- 容量按 `2^(32-prefixlen) - 2` 计算，返回已分配、保留、可用与使用率。

### IP 与绑定 `ipam.ip_addresses` / `ip_bindings` / `ip_history`

- IP 以 `(prefix_id, address)` 唯一，地址必须位于所属网段；
- 网络地址与广播地址不允许登记；
- 同一 IP 的有效期区间不允许重叠（GiST 排他约束 `ex_ipam_ip_bindings_overlap`）；
- 绑定写入 `ip_history`：首次 `BIND`，解绑 `UNBIND`，再次绑定 `REBIND`；
- 解绑后 IP 状态为 `RELEASED`，可再次绑定；
- 资产通过 `asset.assets.id` 关联，接口为空时表示未指定端口。

### 拓扑 `topology.interfaces` / `links`

- 接口名在同一资产内唯一；
- 链路禁止自连，接口对唯一（服务层按 UUID 排序归一化）；
- 一个接口同时只能存在一条链路；
- 链路与接口随资产级联删除。

## 3. 旧数据迁移映射

| 旧表 | 新表 | 说明 |
|---|---|---|
| `public.organizations` | `org.organizations` | 保留 UUID 与编码 |
| `public.regions` | `org.regions` | 保留 UUID、上级与所属组织 |
| `public.intersections` | `site.sites` | 保留 UUID、编码、经纬度 |
| `public.device_types` | `asset.asset_categories` | 设备类型转为资产分类 |
| `public.devices` | `asset.assets` | 保留 UUID；资产编号 = `设备编号-路口编码`；状态映射见下 |
| `public.network_domains` | `ipam.network_domains` | 保留 UUID |
| `public.ip_pools` | `ipam.address_pools` | 保留 UUID 与 CIDR |
| `public.vlans` | `ipam.vlans` | 保留 UUID |
| `public.subnets` | `ipam.prefixes` | 经 `intersection_networks` 关联 VLAN 与路口 |
| `public.device_ips` | `ipam.ip_addresses` + `ip_bindings` | 按 `(网段, 地址)` 去重，绑定保留有效期 |
| `public.ip_reservations` | `ipam.ip_addresses` | 状态 `RESERVED` |

设备状态映射：`PLANNED → REGISTERED`、`ONLINE → ACTIVE`、`OFFLINE/FAULT → MAINTENANCE`、`RETIRED → RETIRED`。

迁移全部使用 `ON CONFLICT DO NOTHING`，重复执行不会产生重复数据；`0006` 的 downgrade 只清理新表，不触碰旧表。
