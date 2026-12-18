"""旧数据迁移核对测试：通过、缺失检出与报告落盘。"""

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import (
    Asset,
    Device,
    DeviceIp,
    DeviceType,
    Intersection,
    IntersectionNetwork,
    IpPool,
    IpReservation,
    NetworkDomain,
    Organization,
    Region,
    Subnet,
    Vlan,
)
from app.services.migrations.legacy_ipam import migrate_legacy_ipam
from app.services.migrations.legacy_verify import verify_legacy_migration
from app.tools.legacy_migration import main as cli_main


def _seed_legacy(db: Session) -> Device:
    suffix = uuid.uuid4().hex[:6].upper()
    org = Organization(code=f"ORG-{suffix}", name="旧组织", org_type="GOV")
    db.add(org)
    db.flush()
    region = Region(code=f"REG-{suffix}", name="旧区域", level=3, organization_id=org.id)
    db.add(region)
    db.flush()

    intersection = Intersection(code=f"INT-{suffix}", name="旧路口", region_id=region.id)
    db.add(intersection)
    db.flush()

    device_type = DeviceType(code=f"TYPE-{suffix}", name="旧类型", category="CONTROL")
    db.add(device_type)
    db.flush()

    device = Device(
        intersection_id=intersection.id,
        device_type_id=device_type.id,
        device_code=f"DEV-{suffix}",
        device_name="旧信号机",
        manufacturer="Vendor",
        model="Model-Y",
        status="ONLINE",
    )
    db.add(device)
    db.flush()

    domain = NetworkDomain(code=f"DOM-{suffix}", name="旧网络域")
    db.add(domain)
    db.flush()
    pool = IpPool(
        network_domain_id=domain.id,
        code=f"POOL-{suffix}",
        name="旧地址池",
        cidr="10.91.0.0/16",
        prefix_length=16,
    )
    db.add(pool)
    db.flush()
    vlan = Vlan(network_domain_id=domain.id, vlan_id=322, vlan_name="旧 VLAN")
    db.add(vlan)
    db.flush()
    network = IntersectionNetwork(
        intersection_id=intersection.id, network_domain_id=domain.id, vlan_id=vlan.id
    )
    db.add(network)
    db.flush()
    subnet = Subnet(
        subnet_code=f"SUB-{suffix}",
        network_id=network.id,
        pool_id=pool.id,
        subnet_type="PRIMARY",
        subnet_sequence=0,
        cidr="10.91.1.0/24",
        network_address="10.91.1.0",
        subnet_mask="255.255.255.0",
        prefix_length=24,
        gateway_ip="10.91.1.1",
        broadcast_address="10.91.1.255",
        usable_start="10.91.1.1",
        usable_end="10.91.1.254",
        total_addresses=256,
        usable_count=254,
        status="ACTIVE",
    )
    db.add(subnet)
    db.flush()

    now = datetime.now(UTC)
    db.add(
        DeviceIp(
            device_id=device.id,
            subnet_id=subnet.id,
            ip_address="10.91.1.20",
            binding_status="ACTIVE",
            valid_from=now - timedelta(days=1),
        )
    )
    db.add(
        IpReservation(
            subnet_id=subnet.id,
            ip_address="10.91.1.1",
            reason="网关",
            status="RESERVED",
        )
    )
    db.flush()
    return device


def _check(report: dict, key: str) -> dict:
    return next(item for item in report["checks"] if item["key"] == key)


def test_verify_reports_pass_after_migration(db_session: Session):
    _seed_legacy(db_session)
    migrate_legacy_ipam(db_session.connection())

    report = verify_legacy_migration(db_session.connection())

    assert report["ok"] is True
    assert report["totals"]["failed"] == 0
    assert report["totals"]["skipped"] == 0
    asset_check = _check(report, "public.devices->asset.assets")
    assert asset_check["status"] == "PASS"
    assert asset_check["migrated_rows"] >= 1
    assert _check(report, "public.device_ips+ip_reservations->ipam.ip_addresses")["status"] == "PASS"
    assert _check(report, "public.devices.status->asset.assets.status")["missing_rows"] == 0


def test_verify_detects_missing_asset(db_session: Session):
    device = _seed_legacy(db_session)
    migrate_legacy_ipam(db_session.connection())

    asset = db_session.get(Asset, device.id)
    assert asset is not None
    db_session.delete(asset)
    db_session.flush()

    report = verify_legacy_migration(db_session.connection())

    assert report["ok"] is False
    asset_check = _check(report, "public.devices->asset.assets")
    assert asset_check["status"] == "FAIL"
    assert asset_check["missing_rows"] == 1
    assert str(device.id) in asset_check["missing_samples"]


def test_cli_verify_writes_json_report(tmp_path, db_available: bool):
    if not db_available:
        pytest.skip("PostgreSQL 不可用，先执行 make dev-up")

    report_path = tmp_path / "legacy-verify.json"
    code = cli_main(["verify", "--report", str(report_path)])

    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert set(payload) >= {"generated_at", "checks", "totals", "ok"}
    assert payload["totals"]["checks"] == len(payload["checks"])
    assert code in (0, 1)
