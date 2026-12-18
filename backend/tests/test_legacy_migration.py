"""旧 public 数据迁移测试：UUID 保留、状态映射与幂等。"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Asset,
    Device,
    DeviceIp,
    DeviceType,
    Intersection,
    IntersectionNetwork,
    IpamAddressPool,
    IpamIpAddress,
    IpamIpBinding,
    IpamNetworkDomain,
    IpamPrefix,
    IpamVlan,
    IpPool,
    IpReservation,
    NetworkDomain,
    Site,
    Subnet,
    Vlan,
)
from app.services.migrations.legacy_ipam import migrate_legacy_ipam


def _count(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def test_migrate_legacy_ipam_idempotent(db_session: Session):
    suffix = uuid.uuid4().hex[:6].upper()
    domain = NetworkDomain(code=f"OLD-{suffix}", name="旧网络域")
    db_session.add(domain)
    db_session.flush()

    pool = IpPool(
        network_domain_id=domain.id,
        code=f"OLD-POOL-{suffix}",
        name="旧地址池",
        cidr="10.90.0.0/16",
        prefix_length=16,
    )
    db_session.add(pool)
    db_session.flush()

    vlan = Vlan(network_domain_id=domain.id, vlan_id=321, vlan_name="旧 VLAN")
    db_session.add(vlan)
    db_session.flush()

    intersection = Intersection(code=f"OLD-INT-{suffix}", name="旧路口")
    db_session.add(intersection)
    db_session.flush()

    network = IntersectionNetwork(
        intersection_id=intersection.id,
        network_domain_id=domain.id,
        vlan_id=vlan.id,
    )
    db_session.add(network)
    db_session.flush()

    subnet = Subnet(
        subnet_code=f"OLD-SUBNET-{suffix}",
        network_id=network.id,
        pool_id=pool.id,
        subnet_type="PRIMARY",
        subnet_sequence=0,
        cidr="10.90.1.0/24",
        network_address="10.90.1.0",
        subnet_mask="255.255.255.0",
        prefix_length=24,
        gateway_ip="10.90.1.1",
        broadcast_address="10.90.1.255",
        usable_start="10.90.1.1",
        usable_end="10.90.1.254",
        total_addresses=256,
        usable_count=254,
        status="ACTIVE",
    )
    db_session.add(subnet)
    db_session.flush()

    device_type = DeviceType(code=f"OLD-TYPE-{suffix}", name="旧设备类型", category="CONTROL")
    db_session.add(device_type)
    db_session.flush()

    device = Device(
        intersection_id=intersection.id,
        device_type_id=device_type.id,
        device_code=f"DEV-{suffix}",
        device_name="旧信号机",
        manufacturer="Vendor",
        model="Model-X",
        serial_number="SN-1",
        status="ONLINE",
    )
    db_session.add(device)
    db_session.flush()

    now = datetime.now(UTC)
    db_session.add(
        DeviceIp(
            device_id=device.id,
            subnet_id=subnet.id,
            ip_address="10.90.1.10",
            binding_status="ACTIVE",
            valid_from=now - timedelta(days=2),
        )
    )
    db_session.add(
        IpReservation(
            subnet_id=subnet.id,
            ip_address="10.90.1.1",
            reason="网关",
            status="RESERVED",
        )
    )
    db_session.flush()

    connection = db_session.connection()
    migrate_legacy_ipam(connection)

    migrated_domain = db_session.scalar(select(IpamNetworkDomain).where(IpamNetworkDomain.id == domain.id))
    assert migrated_domain is not None and migrated_domain.code == domain.code

    migrated_pool = db_session.scalar(select(IpamAddressPool).where(IpamAddressPool.id == pool.id))
    assert migrated_pool is not None and str(migrated_pool.cidr) == "10.90.0.0/16"

    migrated_vlan = db_session.scalar(select(IpamVlan).where(IpamVlan.id == vlan.id))
    assert migrated_vlan is not None and migrated_vlan.vlan_id == 321

    migrated_site = db_session.scalar(select(Site).where(Site.id == intersection.id))
    assert migrated_site is not None and migrated_site.code == intersection.code

    migrated_prefix = db_session.scalar(select(IpamPrefix).where(IpamPrefix.id == subnet.id))
    assert migrated_prefix is not None
    assert str(migrated_prefix.prefix) == "10.90.1.0/24"
    assert migrated_prefix.vlan_id == vlan.id

    migrated_asset = db_session.scalar(select(Asset).where(Asset.id == device.id))
    assert migrated_asset is not None
    assert migrated_asset.asset_no == f"{device.device_code}-{intersection.code}"
    assert migrated_asset.status == "ACTIVE"
    assert migrated_asset.site_id == intersection.id

    assigned = db_session.scalar(
        select(IpamIpAddress).where(
            IpamIpAddress.prefix_id == subnet.id, IpamIpAddress.address == "10.90.1.10"
        )
    )
    assert assigned is not None and assigned.status == "ASSIGNED"
    reserved = db_session.scalar(
        select(IpamIpAddress).where(
            IpamIpAddress.prefix_id == subnet.id, IpamIpAddress.address == "10.90.1.1"
        )
    )
    assert reserved is not None and reserved.status == "RESERVED"

    binding = db_session.scalar(select(IpamIpBinding).where(IpamIpBinding.ip_id == assigned.id))
    assert binding is not None and binding.status == "ACTIVE"
    assert binding.asset_id == device.id

    counts = {
        model: _count(db_session, model)
        for model in (IpamNetworkDomain, IpamAddressPool, IpamVlan, IpamPrefix, IpamIpAddress, IpamIpBinding)
    }
    migrate_legacy_ipam(connection)
    for model, expected in counts.items():
        assert _count(db_session, model) == expected
