"""旧库迁移结果核对：逐表比对旧 public 表与新 schema，输出可审计报告。

核对口径：
- 主键为 UUID 的实体按“旧 UUID 是否全部存在新表”判定，缺失即失败；
- 设备型号按 (厂商, 型号) 自然键比对；
- IP 地址按 (网段, 地址) 去重集合比对，绑定按旧绑定 UUID 比对；
- 旧库表不存在时该项标记 SKIPPED（如全新库或纯新 schema 库）。

报告只读，不修改任何数据，可反复执行。
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

# 旧设备状态到资产状态的映射，与 legacy_ipam.DEVICE_STATUS_TO_ASSET 保持一致
_STATUS_CASE = """
    CASE d.status
        WHEN 'PLANNED' THEN 'REGISTERED'
        WHEN 'ONLINE' THEN 'ACTIVE'
        WHEN 'OFFLINE' THEN 'MAINTENANCE'
        WHEN 'FAULT' THEN 'MAINTENANCE'
        WHEN 'RETIRED' THEN 'RETIRED'
        ELSE 'REGISTERED'
    END
"""

# (检查项, 旧表, 新表)：按 UUID 主键逐条核对
_ID_CHECKS: list[tuple[str, str, str]] = [
    ("组织", "public.organizations", "org.organizations"),
    ("区域", "public.regions", "org.regions"),
    ("路口", "public.intersections", "site.sites"),
    ("设备分类", "public.device_types", "asset.asset_categories"),
    ("资产台账", "public.devices", "asset.assets"),
    ("网络域", "public.network_domains", "ipam.network_domains"),
    ("地址池", "public.ip_pools", "ipam.address_pools"),
    ("VLAN", "public.vlans", "ipam.vlans"),
    ("网段", "public.subnets", "ipam.prefixes"),
    ("IP 绑定", "public.device_ips", "ipam.ip_bindings"),
]


def _scalar(connection: Connection, sql: str, params: dict[str, Any] | None = None) -> int:
    return int(connection.execute(text(sql), params or {}).scalar() or 0)


def _table_exists(connection: Connection, qualified_name: str) -> bool:
    return connection.execute(
        text("SELECT to_regclass(:name)"), {"name": qualified_name}
    ).scalar() is not None


def _id_check(connection: Connection, label: str, legacy: str, target: str) -> dict[str, Any]:
    legacy_count = _scalar(connection, f"SELECT count(*) FROM {legacy}")
    target_count = _scalar(connection, f"SELECT count(*) FROM {target}")
    missing = _scalar(
        connection,
        f"SELECT count(*) FROM {legacy} s "
        f"WHERE NOT EXISTS (SELECT 1 FROM {target} t WHERE t.id = s.id)",
    )
    samples = [
        str(row[0])
        for row in connection.execute(
            text(
                f"SELECT s.id FROM {legacy} s "
                f"WHERE NOT EXISTS (SELECT 1 FROM {target} t WHERE t.id = s.id) "
                f"ORDER BY s.id LIMIT 5"
            )
        ).all()
    ]
    return {
        "key": f"{legacy}->{target}",
        "label": label,
        "legacy_rows": legacy_count,
        "migrated_rows": legacy_count - missing,
        "target_rows": target_count,
        "missing_rows": missing,
        "missing_samples": samples,
        "status": "PASS" if missing == 0 else "FAIL",
    }


def _model_check(connection: Connection) -> dict[str, Any]:
    legacy_sql = """
        SELECT count(*) FROM (
            SELECT DISTINCT manufacturer, model FROM public.devices
            WHERE manufacturer IS NOT NULL AND manufacturer <> ''
              AND model IS NOT NULL AND model <> ''
        ) s
    """
    missing_sql = """
        SELECT count(*) FROM (
            SELECT DISTINCT manufacturer, model FROM public.devices
            WHERE manufacturer IS NOT NULL AND manufacturer <> ''
              AND model IS NOT NULL AND model <> ''
        ) s
        WHERE NOT EXISTS (
            SELECT 1 FROM asset.device_models m WHERE m.vendor = s.manufacturer AND m.model = s.model
        )
    """
    samples_sql = """
        SELECT DISTINCT manufacturer || '/' || model FROM public.devices
        WHERE manufacturer IS NOT NULL AND manufacturer <> ''
          AND model IS NOT NULL AND model <> ''
          AND NOT EXISTS (
              SELECT 1 FROM asset.device_models m
              WHERE m.vendor = public.devices.manufacturer AND m.model = public.devices.model
          )
        LIMIT 5
    """
    legacy_count = _scalar(connection, legacy_sql)
    missing = _scalar(connection, missing_sql)
    return {
        "key": "public.devices->asset.device_models",
        "label": "设备型号（自然键）",
        "legacy_rows": legacy_count,
        "migrated_rows": legacy_count - missing,
        "target_rows": _scalar(connection, "SELECT count(*) FROM asset.device_models"),
        "missing_rows": missing,
        "missing_samples": [str(row[0]) for row in connection.execute(text(samples_sql)).all()],
        "status": "PASS" if missing == 0 else "FAIL",
    }


def _ip_address_check(connection: Connection) -> dict[str, Any]:
    legacy_sql = """
        SELECT count(*) FROM (
            SELECT subnet_id AS prefix_id, host(ip_address)::inet AS address FROM public.device_ips
            UNION
            SELECT subnet_id AS prefix_id, host(ip_address)::inet AS address FROM public.ip_reservations
        ) s
    """
    missing_sql = """
        SELECT count(*) FROM (
            SELECT subnet_id AS prefix_id, host(ip_address)::inet AS address FROM public.device_ips
            UNION
            SELECT subnet_id AS prefix_id, host(ip_address)::inet AS address FROM public.ip_reservations
        ) s
        WHERE NOT EXISTS (
            SELECT 1 FROM ipam.ip_addresses a WHERE a.prefix_id = s.prefix_id AND a.address = s.address
        )
    """
    legacy_count = _scalar(connection, legacy_sql)
    missing = _scalar(connection, missing_sql)
    return {
        "key": "public.device_ips+ip_reservations->ipam.ip_addresses",
        "label": "IP 地址（网段+地址去重）",
        "legacy_rows": legacy_count,
        "migrated_rows": legacy_count - missing,
        "target_rows": _scalar(connection, "SELECT count(*) FROM ipam.ip_addresses"),
        "missing_rows": missing,
        "missing_samples": [],
        "status": "PASS" if missing == 0 else "FAIL",
    }


def _history_check(connection: Connection) -> dict[str, Any]:
    expected_sql = """
        SELECT count(*) FROM public.device_ips d
        JOIN ipam.ip_bindings b ON b.id = d.id
        WHERE b.status = 'RELEASED' AND b.released_at IS NOT NULL
    """
    missing_sql = """
        SELECT count(*) FROM public.device_ips d
        JOIN ipam.ip_bindings b ON b.id = d.id
        WHERE b.status = 'RELEASED' AND b.released_at IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM ipam.ip_history h
              WHERE h.ip_id = b.ip_id AND h.action = 'UNBIND' AND h.occurred_at = b.released_at
          )
    """
    expected = _scalar(connection, expected_sql)
    missing = _scalar(connection, missing_sql)
    return {
        "key": "public.device_ips->ipam.ip_history",
        "label": "IP 解绑历史",
        "legacy_rows": expected,
        "migrated_rows": expected - missing,
        "target_rows": _scalar(connection, "SELECT count(*) FROM ipam.ip_history"),
        "missing_rows": missing,
        "missing_samples": [],
        "status": "PASS" if missing == 0 else "FAIL",
    }


def _status_mapping_check(connection: Connection) -> dict[str, Any]:
    # 旧设备已迁移为资产但状态与映射表不一致，说明迁移口径被破坏
    mismatch_sql = f"""
        SELECT count(*) FROM public.devices d
        JOIN asset.assets a ON a.id = d.id
        WHERE a.status <> {_STATUS_CASE}
    """
    mismatch = _scalar(connection, mismatch_sql)
    return {
        "key": "public.devices.status->asset.assets.status",
        "label": "资产状态映射",
        "legacy_rows": _scalar(connection, "SELECT count(*) FROM public.devices"),
        "migrated_rows": 0,
        "target_rows": 0,
        "missing_rows": mismatch,
        "missing_samples": [],
        "status": "PASS" if mismatch == 0 else "FAIL",
    }


def verify_legacy_migration(connection: Connection) -> dict[str, Any]:
    """执行全部核对项，返回结构化报告（不写库）。"""
    checks: list[dict[str, Any]] = []

    for label, legacy, target in _ID_CHECKS:
        if not _table_exists(connection, legacy):
            checks.append(
                {
                    "key": f"{legacy}->{target}",
                    "label": label,
                    "legacy_rows": 0,
                    "migrated_rows": 0,
                    "target_rows": 0,
                    "missing_rows": 0,
                    "missing_samples": [],
                    "status": "SKIPPED",
                }
            )
            continue
        checks.append(_id_check(connection, label, legacy, target))

    if _table_exists(connection, "public.devices"):
        checks.append(_model_check(connection))
    else:
        checks.append(
            {
                "key": "public.devices->asset.device_models",
                "label": "设备型号（自然键）",
                "legacy_rows": 0,
                "migrated_rows": 0,
                "target_rows": 0,
                "missing_rows": 0,
                "missing_samples": [],
                "status": "SKIPPED",
            }
        )

    if _table_exists(connection, "public.device_ips") and _table_exists(
        connection, "public.ip_reservations"
    ):
        checks.append(_ip_address_check(connection))
    else:
        checks.append(
            {
                "key": "public.device_ips+ip_reservations->ipam.ip_addresses",
                "label": "IP 地址（网段+地址去重）",
                "legacy_rows": 0,
                "migrated_rows": 0,
                "target_rows": 0,
                "missing_rows": 0,
                "missing_samples": [],
                "status": "SKIPPED",
            }
        )

    if _table_exists(connection, "public.device_ips") and _table_exists(
        connection, "ipam.ip_history"
    ):
        checks.append(_history_check(connection))
    else:
        checks.append(
            {
                "key": "public.device_ips->ipam.ip_history",
                "label": "IP 解绑历史",
                "legacy_rows": 0,
                "migrated_rows": 0,
                "target_rows": 0,
                "missing_rows": 0,
                "missing_samples": [],
                "status": "SKIPPED",
            }
        )

    if _table_exists(connection, "public.devices") and _table_exists(
        connection, "asset.assets"
    ):
        checks.append(_status_mapping_check(connection))
    else:
        checks.append(
            {
                "key": "public.devices.status->asset.assets.status",
                "label": "资产状态映射",
                "legacy_rows": 0,
                "migrated_rows": 0,
                "target_rows": 0,
                "missing_rows": 0,
                "missing_samples": [],
                "status": "SKIPPED",
            }
        )

    passed = [item for item in checks if item["status"] == "PASS"]
    failed = [item for item in checks if item["status"] == "FAIL"]
    skipped = [item for item in checks if item["status"] == "SKIPPED"]

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "checks": checks,
        "totals": {
            "checks": len(checks),
            "passed": len(passed),
            "failed": len(failed),
            "skipped": len(skipped),
        },
        "ok": not failed,
    }
