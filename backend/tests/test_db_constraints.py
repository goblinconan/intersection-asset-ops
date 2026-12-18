"""数据库层冲突保护验证：网段重叠、VLAN 唯一、IP 双活绑定、字段校验。"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import DeviceIp, Intersection, IpPool, IpReservation, Subnet, Vlan
from tests.db_helpers import (
    make_device,
    make_device_type,
    make_domain,
    make_intersection,
    make_network,
    make_pool,
    make_subnet,
)


def test_vlan_unique_per_domain_and_reusable_across_domains(db_session: Session) -> None:
    domain_a = make_domain(db_session, "DOM-A")
    domain_b = make_domain(db_session, "DOM-B", "专网 B")

    db_session.add(Vlan(network_domain_id=domain_a.id, vlan_id=120, vlan_name="A-120"))
    db_session.add(Vlan(network_domain_id=domain_b.id, vlan_id=120, vlan_name="B-120"))
    db_session.flush()

    db_session.add(Vlan(network_domain_id=domain_a.id, vlan_id=120, vlan_name="重复"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_vlan_id_out_of_range_rejected(db_session: Session) -> None:
    domain = make_domain(db_session)
    db_session.add(Vlan(network_domain_id=domain.id, vlan_id=4095, vlan_name="非法"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_pool_overlap_rejected_in_same_domain(db_session: Session) -> None:
    domain = make_domain(db_session)
    make_pool(db_session, domain, cidr="10.10.0.0/16", code="POOL-1")

    db_session.add(
        IpPool(
            network_domain_id=domain.id,
            code="POOL-2",
            name="重叠池",
            cidr="10.10.128.0/17",
            prefix_length=17,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_pool_overlap_allowed_across_domains(db_session: Session) -> None:
    domain_a = make_domain(db_session, "DOM-A")
    domain_b = make_domain(db_session, "DOM-B", "专网 B")
    make_pool(db_session, domain_a, cidr="10.10.0.0/16", code="POOL-A")
    make_pool(db_session, domain_b, cidr="10.10.0.0/16", code="POOL-B")
    assert db_session.query(IpPool).filter(IpPool.code.in_(["POOL-A", "POOL-B"])).count() == 2


def test_subnet_overlap_rejected_globally(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain)
    intersection_a = make_intersection(db_session, "TJ-0001", "A 路口")
    intersection_b = make_intersection(db_session, "TJ-0002", "B 路口")
    network_a = make_network(db_session, intersection_a, domain, vlan_id=120)
    network_b = make_network(db_session, intersection_b, domain, vlan_id=121)
    make_subnet(db_session, network_a, pool, cidr="10.10.1.0/28")

    db_session.add(
        Subnet(
            network_id=network_b.id,
            pool_id=pool.id,
            cidr="10.10.1.0/28",
            network_address="10.10.1.0",
            subnet_mask="255.255.255.240",
            prefix_length=28,
            gateway_ip="10.10.1.1",
            broadcast_address="10.10.1.15",
            usable_start="10.10.1.2",
            usable_end="10.10.1.14",
            total_addresses=16,
            usable_count=14,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_disabled_subnet_excluded_from_overlap_constraint(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain)
    intersection = make_intersection(db_session)
    network = make_network(db_session, intersection, domain)
    make_subnet(db_session, network, pool, cidr="10.10.1.0/28", status="ACTIVE")

    # 停用状态的网段不参与重叠判定，可用于历史数据保留
    make_subnet(
        db_session,
        network,
        pool,
        cidr="10.10.1.0/28",
        subnet_type="SUB",
        sequence=1,
        status="DISABLED",
    )

    db_session.add(
        Subnet(
            network_id=network.id,
            pool_id=pool.id,
            subnet_type="SUB",
            subnet_sequence=2,
            cidr="10.10.1.0/28",
            network_address="10.10.1.0",
            subnet_mask="255.255.255.240",
            prefix_length=28,
            gateway_ip="10.10.1.1",
            broadcast_address="10.10.1.15",
            usable_start="10.10.1.2",
            usable_end="10.10.1.14",
            total_addresses=16,
            usable_count=14,
            status="ACTIVE",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_primary_subnet_sequence_unique(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain)
    intersection = make_intersection(db_session)
    network = make_network(db_session, intersection, domain)
    make_subnet(db_session, network, pool, cidr="10.10.1.0/28")

    with pytest.raises(IntegrityError):
        make_subnet(db_session, network, pool, cidr="10.10.2.0/28")
    db_session.rollback()


def test_prefix_length_out_of_supported_range_rejected(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain)
    intersection = make_intersection(db_session)
    network = make_network(db_session, intersection, domain)

    db_session.add(
        Subnet(
            network_id=network.id,
            pool_id=pool.id,
            cidr="10.10.1.0/31",
            network_address="10.10.1.0",
            subnet_mask="255.255.255.254",
            prefix_length=31,
            gateway_ip="10.10.1.1",
            broadcast_address="10.10.1.1",
            usable_start="10.10.1.0",
            usable_end="10.10.1.1",
            total_addresses=2,
            usable_count=2,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_intersection_code_unique(db_session: Session) -> None:
    make_intersection(db_session, "TJ-0001", "A 路口")
    db_session.add(Intersection(code="TJ-0001", name="重复路口"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_device_ip_double_active_binding_rejected(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain)
    intersection = make_intersection(db_session)
    network = make_network(db_session, intersection, domain)
    subnet = make_subnet(db_session, network, pool)
    device_type = make_device_type(db_session)
    device_a = make_device(db_session, intersection, device_type, "DEV-001")
    device_b = make_device(db_session, intersection, device_type, "DEV-002")

    db_session.add(DeviceIp(device_id=device_a.id, subnet_id=subnet.id, ip_address="10.10.1.2"))
    db_session.flush()

    db_session.add(DeviceIp(device_id=device_b.id, subnet_id=subnet.id, ip_address="10.10.1.2"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_device_ip_rebind_allowed_after_release(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain)
    intersection = make_intersection(db_session)
    network = make_network(db_session, intersection, domain)
    subnet = make_subnet(db_session, network, pool)
    device_type = make_device_type(db_session)
    device_a = make_device(db_session, intersection, device_type, "DEV-001")
    device_b = make_device(db_session, intersection, device_type, "DEV-002")

    binding = DeviceIp(device_id=device_a.id, subnet_id=subnet.id, ip_address="10.10.1.2")
    db_session.add(binding)
    db_session.flush()

    released_at = datetime.now(UTC) + timedelta(seconds=1)
    binding.binding_status = "RELEASED"
    binding.valid_to = released_at
    db_session.flush()

    # 新绑定必须从旧绑定失效之后生效，时间段不得重叠
    db_session.add(
        DeviceIp(
            device_id=device_b.id,
            subnet_id=subnet.id,
            ip_address="10.10.1.2",
            valid_from=released_at + timedelta(seconds=1),
        )
    )
    db_session.flush()
    assert db_session.query(DeviceIp).filter(DeviceIp.subnet_id == subnet.id).count() == 2


def test_subnet_network_fields_preserved(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain)
    intersection = make_intersection(db_session)
    network = make_network(db_session, intersection, domain)
    subnet = make_subnet(db_session, network, pool, cidr="10.10.1.0/26")

    assert subnet.cidr == "10.10.1.0/26"
    assert subnet.network_address == "10.10.1.0"
    assert subnet.gateway_ip == "10.10.1.1"
    assert subnet.broadcast_address == "10.10.1.63"
    assert subnet.subnet_mask == "255.255.255.192"
    assert subnet.prefix_length == 26
    assert subnet.usable_count == 62


def test_ip_reservation_unique_per_subnet(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain)
    intersection = make_intersection(db_session)
    network = make_network(db_session, intersection, domain)
    subnet = make_subnet(db_session, network, pool)

    db_session.add(IpReservation(subnet_id=subnet.id, ip_address="10.10.1.1", reason="网关"))
    db_session.flush()
    db_session.add(IpReservation(subnet_id=subnet.id, ip_address="10.10.1.1", reason="重复保留"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
