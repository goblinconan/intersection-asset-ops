"""IPAM 服务层数据库测试：主地址段、VLAN、扩容、地址可分配性与审计。"""

import ipaddress
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, IntersectionNetwork, IpReservation, Subnet, Vlan
from app.services.ipam.errors import IpamConflict, IpamInsufficientCapacity, IpamInvalidRequest
from app.services.ipam.planner import commit_plan, preview_plan
from app.services.ipam.subnet import remaining_capacity, validate_assignable
from app.services.ipam.supplement import activate_subnet, create_supplement, plan_supplement
from tests.db_helpers import (
    make_domain,
    make_intersection,
    make_network,
    make_pool,
    make_subnet,
)


def _commit(db: Session, intersection_id, domain_id, pool_id, **kwargs) -> dict:
    return commit_plan(
        db,
        intersection_id=intersection_id,
        network_domain_id=domain_id,
        pool_id=pool_id,
        **kwargs,
    )


def test_commit_plan_creates_primary_subnet(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.99.0.0/24", code="POOL-P1")
    intersection = make_intersection(db_session, "TJ-1001", "自动规划路口")

    result = _commit(db_session, intersection.id, domain.id, pool.id, device_count=5)

    assert result["subnet"]["cidr"] == "10.99.0.0/28"
    assert result["vlan"]["vlan_id"] == 100
    subnet = db_session.get(Subnet, uuid.UUID(result["created"]["subnet_id"]))
    assert subnet is not None
    assert subnet.subnet_type == "PRIMARY"
    assert subnet.subnet_sequence == 0
    assert str(subnet.gateway_ip) == "10.99.0.1"
    assert str(subnet.broadcast_address) == "10.99.0.15"
    assert str(subnet.usable_start) == "10.99.0.2"
    assert str(subnet.usable_end) == "10.99.0.14"
    assert subnet.usable_count == 14
    assert subnet.reserved_count == 1
    assert subnet.allocated_count == 0
    assert subnet.status == "PLANNED"
    assert remaining_capacity(subnet) == 13

    reservation = db_session.scalar(select(IpReservation).where(IpReservation.subnet_id == subnet.id))
    assert reservation is not None
    assert str(reservation.ip_address) == "10.99.0.1"
    assert reservation.status == "RESERVED"

    network = db_session.get(IntersectionNetwork, subnet.network_id)
    assert network.status == "PLANNED"
    vlan = db_session.get(Vlan, network.vlan_id)
    assert vlan.vlan_id == 100
    assert vlan.status == "IN_USE"

    audit = db_session.scalar(
        select(AuditLog).where(AuditLog.business_type == "subnet", AuditLog.business_id == str(subnet.id))
    )
    assert audit is not None
    assert audit.operation_type == "CREATE"
    assert audit.new_value["cidr"] == "10.99.0.0/28"


def test_preview_plan_does_not_write(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.11.0.0/24", code="POOL-P2")
    intersection = make_intersection(db_session, "TJ-1002", "只读预览路口")

    result = preview_plan(
        db_session,
        intersection_id=intersection.id,
        network_domain_id=domain.id,
        pool_id=pool.id,
        device_count=12,
    )

    assert result["subnet"]["cidr"] == "10.11.0.0/27"
    assert (
        db_session.query(Subnet)
        .filter(
            Subnet.network_id.in_(
                select(IntersectionNetwork.id).where(IntersectionNetwork.intersection_id == intersection.id)
            )
        )
        .count()
        == 0
    )
    assert db_session.query(IntersectionNetwork).filter_by(intersection_id=intersection.id).count() == 0
    assert db_session.query(Vlan).filter_by(network_domain_id=domain.id).count() == 0


def test_second_plan_for_same_network_rejected(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.12.0.0/24", code="POOL-P3")
    intersection = make_intersection(db_session, "TJ-1003", "重复规划路口")
    _commit(db_session, intersection.id, domain.id, pool.id, device_count=5)

    with pytest.raises(IpamConflict):
        preview_plan(
            db_session,
            intersection_id=intersection.id,
            network_domain_id=domain.id,
            pool_id=pool.id,
            device_count=5,
        )


def test_vlan_auto_skips_used_and_reserved(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.13.0.0/24", code="POOL-P4")
    intersection = make_intersection(db_session, "TJ-1004", "VLAN 自动分配路口")
    db_session.add(Vlan(network_domain_id=domain.id, vlan_id=100, vlan_name="已占用", status="IN_USE"))
    db_session.add(Vlan(network_domain_id=domain.id, vlan_id=101, vlan_name="保留", status="RESERVED"))
    db_session.add(Vlan(network_domain_id=domain.id, vlan_id=102, vlan_name="停用", status="DISABLED"))
    db_session.flush()

    result = _commit(db_session, intersection.id, domain.id, pool.id, device_count=5)
    assert result["vlan"]["vlan_id"] == 103
    assert result["vlan"]["is_new"] is True


def test_vlan_explicit_conflict_rejected(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.14.0.0/24", code="POOL-P5")
    intersection = make_intersection(db_session, "TJ-1005", "显式 VLAN 路口")
    db_session.add(Vlan(network_domain_id=domain.id, vlan_id=120, vlan_name="已占用", status="IN_USE"))
    db_session.flush()

    with pytest.raises(IpamConflict):
        _commit(
            db_session,
            intersection.id,
            domain.id,
            pool.id,
            device_count=5,
            vlan_mode="EXPLICIT",
            vlan_id=120,
        )


def test_vlan_explicit_reuses_available_row(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.15.0.0/24", code="POOL-P6")
    intersection = make_intersection(db_session, "TJ-1006", "复用 VLAN 路口")
    db_session.add(Vlan(network_domain_id=domain.id, vlan_id=130, vlan_name="预留", status="AVAILABLE"))
    db_session.flush()

    result = _commit(
        db_session,
        intersection.id,
        domain.id,
        pool.id,
        device_count=5,
        vlan_mode="EXPLICIT",
        vlan_id=130,
    )
    assert result["vlan"]["vlan_id"] == 130
    assert result["vlan"]["is_new"] is False
    vlan = db_session.scalar(select(Vlan).where(Vlan.network_domain_id == domain.id, Vlan.vlan_id == 130))
    assert vlan.status == "IN_USE"


def test_exhausted_pool_rejected(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.16.0.0/28", code="POOL-P7")
    other = make_intersection(db_session, "TJ-1007", "已占用路口")
    other_network = make_network(db_session, other, domain, vlan_id=500)
    make_subnet(db_session, other_network, pool, cidr="10.16.0.0/28", status="ACTIVE")

    intersection = make_intersection(db_session, "TJ-1008", "待规划路口")
    with pytest.raises(IpamInsufficientCapacity):
        _commit(db_session, intersection.id, domain.id, pool.id, device_count=5)


def test_validate_assignable_rejects_special_addresses(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.17.0.0/24", code="POOL-P8")
    intersection = make_intersection(db_session, "TJ-1009", "地址校验路口")
    network = make_network(db_session, intersection, domain, vlan_id=501)
    subnet = make_subnet(db_session, network, pool, cidr="10.17.0.0/28")

    assert validate_assignable(subnet, "10.17.0.5") == "10.17.0.5"
    for bad_ip, reason in (
        ("10.17.0.0", "NETWORK_ADDRESS"),
        ("10.17.0.15", "BROADCAST_ADDRESS"),
        ("10.17.0.1", "GATEWAY_ADDRESS"),
        ("10.17.1.5", "OUT_OF_SUBNET"),
    ):
        with pytest.raises(IpamInvalidRequest) as excinfo:
            validate_assignable(subnet, bad_ip)
        assert excinfo.value.code == "IPAM_INVALID_REQUEST"
        assert excinfo.value.details["reason"] == reason

    with pytest.raises(IpamInvalidRequest) as excinfo:
        validate_assignable(subnet, "10.17.0.2", reserved_ips={"10.17.0.2"})
    assert excinfo.value.details["reason"] == "RESERVED_ADDRESS"


def test_supplement_plan_and_activation(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.18.0.0/24", code="POOL-P9")
    intersection = make_intersection(db_session, "TJ-1010", "扩容路口")
    result = _commit(db_session, intersection.id, domain.id, pool.id, device_count=5)

    subnet = db_session.get(Subnet, uuid.UUID(result["created"]["subnet_id"]))
    subnet.allocated_count = subnet.usable_count - subnet.reserved_count
    db_session.flush()
    assert remaining_capacity(subnet) == 0

    network = db_session.get(IntersectionNetwork, subnet.network_id)
    plan = plan_supplement(
        db_session,
        network=network,
        anchor=subnet,
        intersection_code=intersection.code,
        device_count=5,
    )
    assert plan.details.cidr == "10.18.0.16/28"
    assert plan.sequence == 1
    assert plan.vlan_number == 100
    assert plan.subnet_code.endswith("SUB-01")
    assert not ipaddress.ip_network(plan.details.cidr).overlaps(ipaddress.ip_network(subnet.cidr))

    created = create_supplement(
        db_session, network=network, plan=plan, reason="新增 5 台电子警察", created_by="tester"
    )
    assert created.status == "PENDING_NETWORK"
    assert created.subnet_type == "SUB"
    assert str(created.gateway_ip) == "10.18.0.17"
    assert created.reserved_count == 1
    assert created.network_id == subnet.network_id

    activated_network = activate_subnet(db_session, created)
    assert created.status == "ACTIVE"
    assert activated_network.status == "ACTIVE"
    # 原地址段与设备 IP 不受影响
    assert str(subnet.cidr) == "10.18.0.0/28"
    assert subnet.allocated_count == subnet.usable_count - subnet.reserved_count


def test_supplement_skipped_when_capacity_sufficient(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.19.0.0/24", code="POOL-P10")
    intersection = make_intersection(db_session, "TJ-1011", "容量充足路口")
    result = _commit(db_session, intersection.id, domain.id, pool.id, device_count=5)

    subnet = db_session.get(Subnet, uuid.UUID(result["created"]["subnet_id"]))
    network = db_session.get(IntersectionNetwork, subnet.network_id)
    with pytest.raises(IpamConflict):
        plan_supplement(
            db_session,
            network=network,
            anchor=subnet,
            intersection_code=intersection.code,
            device_count=2,
        )


def test_supplement_inherits_original_vlan(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.20.0.0/24", code="POOL-P11")
    intersection = make_intersection(db_session, "TJ-1012", "VLAN 继承路口")
    result = _commit(
        db_session,
        intersection.id,
        domain.id,
        pool.id,
        device_count=5,
        vlan_mode="EXPLICIT",
        vlan_id=120,
    )
    subnet = db_session.get(Subnet, uuid.UUID(result["created"]["subnet_id"]))
    network = db_session.get(IntersectionNetwork, subnet.network_id)
    original_vlan = network.vlan_id
    subnet.allocated_count = subnet.usable_count - subnet.reserved_count
    db_session.flush()

    plan = plan_supplement(
        db_session,
        network=network,
        anchor=subnet,
        intersection_code=intersection.code,
        device_count=5,
    )
    created = create_supplement(
        db_session, network=network, plan=plan, reason="容量不足扩容", created_by="tester"
    )
    assert plan.vlan_number == 120
    assert network.vlan_id == original_vlan
    assert created.status == "PENDING_NETWORK"


def test_progress_requires_valid_state_transition(db_session: Session) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.21.0.0/24", code="POOL-P12")
    intersection = make_intersection(db_session, "TJ-1013", "状态机路口")
    result = _commit(db_session, intersection.id, domain.id, pool.id, device_count=5)
    subnet = db_session.get(Subnet, uuid.UUID(result["created"]["subnet_id"]))

    activate_subnet(db_session, subnet)
    assert subnet.status == "ACTIVE"
    with pytest.raises(IpamConflict):
        activate_subnet(db_session, subnet)
