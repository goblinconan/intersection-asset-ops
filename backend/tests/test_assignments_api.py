"""设备 IP 绑定与保留地址接口测试：生命周期、冲突校验与角色守卫。"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import AuditLog, Device, DeviceIp, Subnet
from tests.db_helpers import (
    make_device,
    make_device_type,
    make_domain,
    make_intersection,
    make_network,
    make_pool,
    make_subnet,
)

API = "/api/v1"


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _cidr() -> str:
    token = uuid.uuid4().int
    return f"10.{60 + token % 100}.{token // 100 % 250}.0/28"


@pytest.fixture
def api(db_session: Session):
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def viewer_api(db_session: Session):
    viewer = UserContext(
        subject="test-viewer",
        username="viewer",
        display_name="只读用户",
        email=None,
        roles=frozenset({"VIEWER"}),
        expires_at=0,
    )
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: viewer
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def scene(db_session: Session):
    """同一路口下的设备与 ACTIVE 地址段，供绑定用例复用。"""
    domain = make_domain(db_session, code=f"B6-{_suffix()}")
    pool = make_pool(db_session, domain, cidr="10.40.0.0/16", code=f"B6-P-{_suffix()}")
    intersection = make_intersection(db_session, f"TJ-B6-{_suffix()}", "B6 测试路口")
    network = make_network(db_session, intersection, domain)
    subnet = make_subnet(db_session, network, pool, cidr=_cidr(), status="ACTIVE")
    device = make_device(db_session, intersection, make_device_type(db_session), code=f"DEV-{_suffix()}")
    return {"intersection": intersection, "subnet": subnet, "device": device, "network": network}


def _bind(api: TestClient, device_id, subnet_id, ip: str, reason: str = "新装设备分配地址"):
    return api.post(
        f"{API}/devices/{device_id}/ips",
        json={"subnet_id": str(subnet_id), "ip_address": ip, "reason": reason},
    )


def test_bind_device_ip_activates_binding(scene, api: TestClient) -> None:
    subnet: Subnet = scene["subnet"]
    device: Device = scene["device"]
    ip = f"{str(subnet.network_address).rsplit('.', 1)[0]}.2"

    response = _bind(api, device.id, subnet.id, ip)

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["binding"]["binding_status"] == "ACTIVE"
    assert data["binding"]["ip_address"] == ip
    assert data["released"] == []
    assert data["subnet"]["allocated_count"] == 1


def test_bind_rejects_address_outside_subnet(scene, api: TestClient) -> None:
    subnet: Subnet = scene["subnet"]

    response = _bind(api, scene["device"].id, subnet.id, "192.168.200.10")

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "IPAM_INVALID_REQUEST"
    assert body["details"]["reason"] == "OUT_OF_SUBNET"


def test_bind_rejects_gateway_address(scene, api: TestClient) -> None:
    subnet: Subnet = scene["subnet"]

    response = _bind(api, scene["device"].id, subnet.id, str(subnet.gateway_ip))

    assert response.status_code == 422
    assert response.json()["error"]["details"]["reason"] == "GATEWAY_ADDRESS"


def test_bind_rejects_reserved_address(scene, api: TestClient) -> None:
    subnet: Subnet = scene["subnet"]
    prefix = str(subnet.network_address).rsplit(".", 1)[0]
    reserved_ip = f"{prefix}.5"

    created = api.post(
        f"{API}/subnets/{subnet.id}/reservations",
        json={"ip_address": reserved_ip, "reason": "互联地址"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["subnet"]["reserved_count"] == 1

    response = _bind(api, scene["device"].id, subnet.id, reserved_ip)
    assert response.status_code == 422
    assert response.json()["error"]["details"]["reason"] == "RESERVED_ADDRESS"


def test_bind_conflict_when_ip_taken(scene, api: TestClient, db_session: Session) -> None:
    subnet: Subnet = scene["subnet"]
    other = make_device(
        db_session,
        scene["intersection"],
        make_device_type(db_session),
        code=f"DEV-OTHER-{_suffix()}",
    )
    ip = f"{str(subnet.network_address).rsplit('.', 1)[0]}.2"
    assert _bind(api, scene["device"].id, subnet.id, ip).status_code == 200

    response = _bind(api, other.id, subnet.id, ip)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IPAM_CONFLICT"


def test_bind_new_ip_releases_previous_binding(scene, api: TestClient, db_session: Session) -> None:
    subnet: Subnet = scene["subnet"]
    device: Device = scene["device"]
    prefix = str(subnet.network_address).rsplit(".", 1)[0]

    first = _bind(api, device.id, subnet.id, f"{prefix}.2")
    assert first.status_code == 200
    first_id = first.json()["binding"]["id"]

    second = _bind(api, device.id, subnet.id, f"{prefix}.3", reason="设备换址")
    assert second.status_code == 200, second.text
    data = second.json()
    assert data["released"] == [{"id": first_id, "ip_address": f"{prefix}.2"}]
    assert data["subnet"]["allocated_count"] == 1

    previous = db_session.get(DeviceIp, uuid.UUID(first_id))
    assert previous is not None
    assert previous.binding_status == "RELEASED"
    assert previous.valid_to is not None

    history = db_session.scalars(select(DeviceIp).where(DeviceIp.device_id == device.id)).all()
    assert len(history) == 2


def test_release_binding_keeps_history(scene, api: TestClient, db_session: Session) -> None:
    subnet: Subnet = scene["subnet"]
    device: Device = scene["device"]
    ip = f"{str(subnet.network_address).rsplit('.', 1)[0]}.2"
    binding_id = _bind(api, device.id, subnet.id, ip).json()["binding"]["id"]

    response = api.post(
        f"{API}/devices/{device.id}/ips/{binding_id}/release",
        json={"reason": "设备退役"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["binding"]["binding_status"] == "RELEASED"
    assert data["binding"]["valid_to"] is not None
    assert data["subnet"]["allocated_count"] == 0

    repeated = api.post(
        f"{API}/devices/{device.id}/ips/{binding_id}/release",
        json={"reason": "重复释放"},
    )
    assert repeated.status_code == 409


def test_bind_rejects_subnet_of_another_intersection(scene, api: TestClient, db_session: Session) -> None:
    other_domain = make_domain(db_session, code=f"B6-X-{_suffix()}")
    other_pool = make_pool(db_session, other_domain, cidr="10.41.0.0/16", code=f"B6-XP-{_suffix()}")
    other_intersection = make_intersection(db_session, f"TJ-B6X-{_suffix()}", "其他路口")
    other_network = make_network(db_session, other_intersection, other_domain, vlan_id=130)
    other_subnet = make_subnet(db_session, other_network, other_pool, cidr=_cidr(), status="ACTIVE")

    response = _bind(api, scene["device"].id, other_subnet.id, f"{other_subnet.network_address}")

    assert response.status_code == 409
    assert "不属于设备所在路口" in response.json()["error"]["message"]


def test_bind_writes_audit_log(scene, api: TestClient, db_session: Session) -> None:
    subnet: Subnet = scene["subnet"]
    ip = f"{str(subnet.network_address).rsplit('.', 1)[0]}.2"

    response = _bind(api, scene["device"].id, subnet.id, ip, reason="新装信号机")
    assert response.status_code == 200
    binding_id = response.json()["binding"]["id"]

    log = db_session.scalar(
        select(AuditLog).where(
            AuditLog.business_type == "device_ip",
            AuditLog.business_id == binding_id,
            AuditLog.operation_type == "CREATE",
        )
    )
    assert log is not None
    assert log.new_value is not None
    assert log.new_value["ip_address"] == ip


def test_reservation_lifecycle(scene, api: TestClient, db_session: Session) -> None:
    subnet: Subnet = scene["subnet"]
    ip = f"{str(subnet.network_address).rsplit('.', 1)[0]}.6"

    created = api.post(
        f"{API}/subnets/{subnet.id}/reservations",
        json={"ip_address": ip, "reason": "网络设备管理地址"},
    )
    assert created.status_code == 200, created.text
    reservation_id = created.json()["reservation"]["id"]

    duplicated = api.post(
        f"{API}/subnets/{subnet.id}/reservations",
        json={"ip_address": ip, "reason": "重复保留"},
    )
    assert duplicated.status_code == 422
    assert duplicated.json()["error"]["details"]["reason"] == "RESERVED_ADDRESS"

    released = api.post(
        f"{API}/subnets/{subnet.id}/reservations/{reservation_id}/release",
        json={"reason": "地址规划调整"},
    )
    assert released.status_code == 200, released.text
    assert released.json()["reservation"]["status"] == "RELEASED"
    assert released.json()["subnet"]["reserved_count"] == 0

    # 释放后可重新保留，复用原记录避免唯一约束冲突
    again = api.post(
        f"{API}/subnets/{subnet.id}/reservations",
        json={"ip_address": ip, "reason": "重新保留"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["reservation"]["id"] == reservation_id
    assert again.json()["subnet"]["reserved_count"] == 1


def test_reservation_rejects_bound_address(scene, api: TestClient) -> None:
    subnet: Subnet = scene["subnet"]
    ip = f"{str(subnet.network_address).rsplit('.', 1)[0]}.2"
    assert _bind(api, scene["device"].id, subnet.id, ip).status_code == 200

    response = api.post(
        f"{API}/subnets/{subnet.id}/reservations",
        json={"ip_address": ip, "reason": "尝试保留已分配地址"},
    )

    assert response.status_code == 409
    assert "已分配给设备" in response.json()["error"]["message"]


def test_viewer_cannot_bind_or_reserve(scene, viewer_api: TestClient) -> None:
    subnet: Subnet = scene["subnet"]
    ip = f"{str(subnet.network_address).rsplit('.', 1)[0]}.2"

    bind_response = _bind(viewer_api, scene["device"].id, subnet.id, ip)
    reserve_response = viewer_api.post(
        f"{API}/subnets/{subnet.id}/reservations",
        json={"ip_address": ip, "reason": "无权限保留"},
    )

    assert bind_response.status_code == 403
    assert reserve_response.status_code == 403
