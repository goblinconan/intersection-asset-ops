"""旧 public schema 到新 org/site/asset/ipam schema 的数据迁移。

设计原则（设计文档 §13）：
- 不删除旧表，新旧并行；
- 保留原 UUID 主键，保证旧模块与新模块引用一致；
- 迁移语句幂等，可重复执行；
- 设备台账迁移为资产时，资产编号由“设备编号 + 路口编码”派生，状态映射到资产状态机。
"""

from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

# 旧设备状态到资产状态的映射
DEVICE_STATUS_TO_ASSET = {
    "PLANNED": "REGISTERED",
    "ONLINE": "ACTIVE",
    "OFFLINE": "MAINTENANCE",
    "FAULT": "MAINTENANCE",
    "RETIRED": "RETIRED",
}


def _statements() -> list[tuple[str, str]]:
    """返回 (说明, SQL) 列表，按依赖顺序执行。"""

    return [
        (
            "组织",
            """
            INSERT INTO org.organizations (id, code, name, parent_id, org_type, status, description,
                                           created_at, updated_at)
            SELECT id, code, name, parent_id, COALESCE(org_type, 'GOV'), status, description,
                   created_at, updated_at
            FROM public.organizations
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "区域",
            """
            INSERT INTO org.regions (id, code, name, parent_id, level, organization_id, status,
                                     description, created_at, updated_at)
            SELECT id, code, name, parent_id, level, organization_id, status, description,
                   created_at, updated_at
            FROM public.regions
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "路口",
            """
            INSERT INTO site.sites (id, code, name, region_id, organization_id, address,
                                    longitude, latitude, status, description,
                                    created_at, updated_at)
            SELECT id, code, name, region_id, NULL, NULL,
                   longitude, latitude, status, description,
                   created_at, updated_at
            FROM public.intersections
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "设备分类（由设备类型派生）",
            """
            INSERT INTO asset.asset_categories (id, code, name, parent_id, description,
                                                created_at, updated_at)
            SELECT id, code, name, NULL, description, created_at, updated_at
            FROM public.device_types
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "设备型号（由设备厂商型号去重）",
            """
            INSERT INTO asset.device_models (vendor, model, category_id, description)
            SELECT DISTINCT ON (manufacturer, model) manufacturer, model, NULL, NULL
            FROM public.devices
            WHERE manufacturer IS NOT NULL AND manufacturer <> ''
              AND model IS NOT NULL AND model <> ''
            ORDER BY manufacturer, model
            ON CONFLICT (vendor, model) DO NOTHING
            """,
        ),
        (
            "资产台账（由设备迁移）",
            """
            INSERT INTO asset.assets (id, asset_no, name, serial_no, category_id, model_id,
                                      site_id, room_id, rack_id, organization_id, status,
                                      purchased_at, warranty_end, installed_at, description,
                                      created_at, updated_at)
            SELECT d.id,
                   LEFT(d.device_code || '-' || i.code, 64),
                   d.device_name,
                   d.serial_number,
                   d.device_type_id,
                   dm.id,
                   d.intersection_id,
                   NULL, NULL, NULL,
                   CASE d.status
                       WHEN 'PLANNED' THEN 'REGISTERED'
                       WHEN 'ONLINE' THEN 'ACTIVE'
                       WHEN 'OFFLINE' THEN 'MAINTENANCE'
                       WHEN 'FAULT' THEN 'MAINTENANCE'
                       WHEN 'RETIRED' THEN 'RETIRED'
                       ELSE 'REGISTERED'
                   END,
                   NULL, NULL,
                   CASE WHEN d.status = 'ONLINE' THEN d.created_at ELSE NULL END,
                   d.description,
                   d.created_at, d.updated_at
            FROM public.devices d
            JOIN public.intersections i ON i.id = d.intersection_id
            LEFT JOIN asset.device_models dm
                   ON dm.vendor = d.manufacturer AND dm.model = d.model
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "资产建档事件",
            """
            INSERT INTO asset.asset_lifecycle_events (asset_id, event_type, from_status, to_status,
                                                      operator, reason, occurred_at)
            SELECT a.id, 'CREATE', NULL, a.status, 'migration', '旧设备台账迁移', a.created_at
            FROM asset.assets a
            WHERE a.id IN (SELECT id FROM public.devices)
              AND NOT EXISTS (
                  SELECT 1 FROM asset.asset_lifecycle_events e
                  WHERE e.asset_id = a.id AND e.event_type = 'CREATE'
              )
            """,
        ),
        (
            "网络域",
            """
            INSERT INTO ipam.network_domains (id, code, name, status, description,
                                              created_at, updated_at)
            SELECT id, code, name, status, description, created_at, updated_at
            FROM public.network_domains
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "地址池",
            """
            INSERT INTO ipam.address_pools (id, network_domain_id, code, name, cidr,
                                            prefix_length, address_family, status, description,
                                            created_at, updated_at)
            SELECT id, network_domain_id, code, name, cidr, prefix_length, address_family,
                   status, description, created_at, updated_at
            FROM public.ip_pools
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "VLAN",
            """
            INSERT INTO ipam.vlans (id, network_domain_id, vlan_id, name, status, locked,
                                    description, created_at, updated_at)
            SELECT id, network_domain_id, vlan_id, vlan_name, status, locked,
                   description, created_at, updated_at
            FROM public.vlans
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "网段",
            """
            INSERT INTO ipam.prefixes (id, code, pool_id, vlan_id, site_id, parent_id,
                                       prefix, prefix_length, role, sequence, gateway, status,
                                       description, created_at, updated_at)
            SELECT s.id, s.subnet_code, s.pool_id, n.vlan_id, n.intersection_id, NULL,
                   s.cidr, s.prefix_length, s.subnet_type, s.subnet_sequence, s.gateway_ip,
                   s.status, s.description, s.created_at, s.updated_at
            FROM public.subnets s
            JOIN public.intersection_networks n ON n.id = s.network_id
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "IP 地址（设备绑定）",
            """
            INSERT INTO ipam.ip_addresses (prefix_id, address, status, description,
                                           created_at, updated_at)
            SELECT d.subnet_id,
                   host(d.ip_address)::inet,
                   CASE WHEN bool_or(d.binding_status = 'ACTIVE') THEN 'ASSIGNED' ELSE 'RELEASED' END,
                   NULL,
                   MIN(d.valid_from),
                   COALESCE(MAX(d.valid_to), MIN(d.valid_from))
            FROM public.device_ips d
            GROUP BY d.subnet_id, host(d.ip_address)
            ON CONFLICT (prefix_id, address) DO NOTHING
            """,
        ),
        (
            "IP 地址（保留地址）",
            """
            INSERT INTO ipam.ip_addresses (prefix_id, address, status, description,
                                           created_at, updated_at)
            SELECT r.subnet_id, host(r.ip_address)::inet, 'RESERVED', r.reason,
                   r.created_at, r.updated_at
            FROM public.ip_reservations r
            ON CONFLICT (prefix_id, address) DO NOTHING
            """,
        ),
        (
            "IP 绑定",
            """
            INSERT INTO ipam.ip_bindings (id, ip_id, asset_id, interface_id, status,
                                          bound_at, released_at, note, created_at, updated_at)
            SELECT d.id, a.id, aa.id, NULL, d.binding_status,
                   d.valid_from, d.valid_to, d.change_reason,
                   d.valid_from, COALESCE(d.valid_to, d.valid_from)
            FROM public.device_ips d
            JOIN ipam.ip_addresses a
              ON a.prefix_id = d.subnet_id AND a.address = host(d.ip_address)::inet
            LEFT JOIN asset.assets aa ON aa.id = d.device_id
            ON CONFLICT DO NOTHING
            """,
        ),
        (
            "IP 解绑历史",
            """
            INSERT INTO ipam.ip_history (ip_id, old_asset_id, new_asset_id, action, operator,
                                         occurred_at, note)
            SELECT b.ip_id, b.asset_id, NULL, 'UNBIND', 'migration', b.released_at, '旧绑定结束'
            FROM ipam.ip_bindings b
            WHERE b.status = 'RELEASED' AND b.released_at IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM ipam.ip_history h
                  WHERE h.ip_id = b.ip_id AND h.action = 'UNBIND'
                    AND h.occurred_at = b.released_at
              )
            """,
        ),
    ]


def migrate_legacy_ipam(connection: Connection) -> dict[str, Any]:
    """执行旧数据迁移，返回各步骤写入行数。"""
    result: dict[str, Any] = {}
    for label, sql in _statements():
        rowcount = connection.execute(text(sql)).rowcount
        result[label] = int(rowcount or 0)
    return result
