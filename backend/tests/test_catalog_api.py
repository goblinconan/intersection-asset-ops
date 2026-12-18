"""B4 查询与维护接口测试：分页、筛选、详情、搜索、概览与角色守卫。"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import DeviceIp, IpReservation, Region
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
def planner_api(db_session: Session):
    planner = UserContext(
        subject="test-planner",
        username="planner",
        display_name="规划员",
        email=None,
        roles=frozenset({"PLANNER"}),
        expires_at=0,
    )
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: planner
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _make_region(db: Session) -> Region:
    region = Region(code=f"B4-{_suffix()}", name="B4 测试区", level=3)
    db.add(region)
    db.flush()
    return region


def test_options_api(api: TestClient) -> None:
    response = api.get(f"{API}/options")
    assert response.status_code == 200
    data = response.json()
    for key in ("network_domains", "device_types", "regions", "pools", "intersections"):
        assert isinstance(data[key], list)


def test_intersections_list_filters_and_counts(db_session: Session, api: TestClient) -> None:
    region = _make_region(db_session)
    code = f"B4-I-{_suffix()}"
    intersection = make_intersection(db_session, code, "B4 列表路口")
    intersection.region_id = region.id
    domain = make_domain(db_session, code=f"D-{_suffix()}")
    pool = make_pool(db_session, domain, cidr="10.90.0.0/24", code=f"P-{_suffix()}")
    network = make_network(db_session, intersection, domain, vlan_id=321)
    make_subnet(db_session, network, pool, cidr="10.90.0.0/28")
    device_type = make_device_type(db_session)
    make_device(db_session, intersection, device_type, code="DEV-B4-1")
    db_session.flush()

    response = api.get(
        f"{API}/intersections",
        params={"keyword": code, "region_id": str(region.id), "status": "PLANNING"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["page"] == 1 and data["page_size"] == 20
    item = data["items"][0]
    assert item["code"] == code
    assert item["region"]["id"] == str(region.id)
    assert item["network_count"] == 1
    assert item["subnet_count"] == 1
    assert item["device_count"] == 1

    empty = api.get(f"{API}/intersections", params={"keyword": code, "status": "ACTIVE"})
    assert empty.json()["total"] == 0


def test_intersection_detail_contains_network_and_devices(db_session: Session, api: TestClient) -> None:
    intersection = make_intersection(db_session, f"B4-D-{_suffix()}", "B4 详情路口")
    domain = make_domain(db_session, code=f"D-{_suffix()}")
    pool = make_pool(db_session, domain, cidr="10.91.0.0/24", code=f"P-{_suffix()}")
    network = make_network(db_session, intersection, domain, vlan_id=322)
    subnet = make_subnet(db_session, network, pool, cidr="10.91.0.0/28")
    device_type = make_device_type(db_session)
    device = make_device(db_session, intersection, device_type, code="DEV-B4-2")
    binding = DeviceIp(
        device_id=device.id,
        subnet_id=subnet.id,
        ip_address="10.91.0.10",
        binding_status="ACTIVE",
    )
    db_session.add(binding)
    db_session.flush()

    response = api.get(f"{API}/intersections/{intersection.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["code"] == intersection.code
    assert len(data["networks"]) == 1
    assert data["networks"][0]["vlan"]["vlan_id"] == 322
    assert data["networks"][0]["subnets"][0]["cidr"] == "10.91.0.0/28"
    assert len(data["devices"]) == 1
    assert data["devices"][0]["ip_address"] == "10.91.0.10"
    assert data["device_summary"]["total"] == 1


def test_intersection_detail_unknown_returns_404(api: TestClient) -> None:
    response = api.get(f"{API}/intersections/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_create_and_update_intersection(planner_api: TestClient, db_session: Session) -> None:
    region = _make_region(db_session)
    code = f"B4-N-{_suffix()}"
    created = planner_api.post(
        f"{API}/intersections",
        json={
            "code": code,
            "name": "B4 新建路口",
            "region_id": str(region.id),
            "longitude": 117.2,
            "latitude": 39.1,
            "status": "PLANNING",
            "description": "由接口创建",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["code"] == code
    assert body["region"]["id"] == str(region.id)

    duplicated = planner_api.post(f"{API}/intersections", json={"code": code, "name": "重复编码"})
    assert duplicated.status_code == 409
    assert duplicated.json()["error"]["code"] == "CONFLICT"

    updated = planner_api.patch(
        f"{API}/intersections/{body['id']}",
        json={"name": "B4 更新路口", "status": "ACTIVE"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "B4 更新路口"
    assert updated.json()["status"] == "ACTIVE"

    empty = planner_api.patch(f"{API}/intersections/{body['id']}", json={})
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "VALIDATION_ERROR"


def test_viewer_cannot_create_or_update_intersection(viewer_api: TestClient, db_session: Session) -> None:
    intersection = make_intersection(db_session, f"B4-V-{_suffix()}", "只读路口")
    response = viewer_api.post(f"{API}/intersections", json={"code": f"B4-X-{_suffix()}", "name": "越权"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"

    update = viewer_api.patch(f"{API}/intersections/{intersection.id}", json={"name": "越权更新"})
    assert update.status_code == 403


def test_pools_list_and_detail(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session, code=f"D-{_suffix()}")
    code = f"B4-POOL-{_suffix()}"
    pool = make_pool(db_session, domain, cidr="10.92.0.0/16", code=code)
    intersection = make_intersection(db_session, f"B4-P-{_suffix()}", "地址池路口")
    network = make_network(db_session, intersection, domain, vlan_id=323)
    make_subnet(db_session, network, pool, cidr="10.92.1.0/28")
    db_session.flush()

    response = api.get(f"{API}/pools", params={"keyword": code})
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["network_domain"]["id"] == str(domain.id)
    assert item["subnet_count"] == 1
    assert item["total_capacity"] == 65534
    assert 0 < item["utilization"] < 1

    detail = api.get(f"{API}/pools/{pool.id}")
    assert detail.status_code == 200
    assert detail.json()["subnets"][0]["cidr"] == "10.92.1.0/28"


def test_create_pool_and_reject_overlap(planner_api: TestClient, db_session: Session) -> None:
    domain = make_domain(db_session, code=f"D-{_suffix()}")
    code = f"B4-NP-{_suffix()}"
    created = planner_api.post(
        f"{API}/pools",
        json={
            "network_domain_id": str(domain.id),
            "code": code,
            "name": "B4 新建地址池",
            "cidr": "10.97.0.0/16",
            "description": "接口创建",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["cidr"] == "10.97.0.0/16"
    assert body["prefix_length"] == 16
    assert body["total_capacity"] == 65534

    overlap = planner_api.post(
        f"{API}/pools",
        json={
            "network_domain_id": str(domain.id),
            "code": f"B4-OP-{_suffix()}",
            "name": "重叠地址池",
            "cidr": "10.97.128.0/17",
        },
    )
    assert overlap.status_code == 409
    assert overlap.json()["error"]["code"] == "CONFLICT"

    misaligned = planner_api.post(
        f"{API}/pools",
        json={
            "network_domain_id": str(domain.id),
            "code": f"B4-BAD-{_suffix()}",
            "name": "未对齐地址池",
            "cidr": "10.98.0.1/16",
        },
    )
    assert misaligned.status_code == 422
    assert misaligned.json()["error"]["code"] == "VALIDATION_ERROR"

    updated = planner_api.patch(f"{API}/pools/{body['id']}", json={"status": "RESERVED"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "RESERVED"

    empty = planner_api.patch(f"{API}/pools/{body['id']}", json={})
    assert empty.status_code == 422


def test_viewer_cannot_create_pool(viewer_api: TestClient, db_session: Session) -> None:
    domain = make_domain(db_session, code=f"D-{_suffix()}")
    response = viewer_api.post(
        f"{API}/pools",
        json={
            "network_domain_id": str(domain.id),
            "code": f"B4-VP-{_suffix()}",
            "name": "越权地址池",
            "cidr": "10.99.0.0/16",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_subnets_list_and_detail(db_session: Session, api: TestClient) -> None:
    intersection = make_intersection(db_session, f"B4-S-{_suffix()}", "地址段路口")
    domain = make_domain(db_session, code=f"D-{_suffix()}")
    pool = make_pool(db_session, domain, cidr="10.93.0.0/24", code=f"P-{_suffix()}")
    network = make_network(db_session, intersection, domain, vlan_id=324)
    subnet = make_subnet(db_session, network, pool, cidr="10.93.0.0/28")
    db_session.add(IpReservation(subnet_id=subnet.id, ip_address="10.93.0.10", reason="互联地址"))
    db_session.flush()

    response = api.get(
        f"{API}/subnets",
        params={"intersection_id": str(intersection.id), "status": "PLANNED"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["cidr"] == "10.93.0.0/28"
    assert item["intersection"]["code"] == intersection.code
    assert item["vlan"]["vlan_id"] == 324
    assert item["remaining_capacity"] == item["usable_count"] - item["reserved_count"]

    detail = api.get(f"{API}/subnets/{subnet.id}")
    assert detail.status_code == 200
    detail_data = detail.json()
    assert detail_data["reservations"][0]["ip_address"] == "10.93.0.10"
    assert detail_data["device_bindings"] == []


def test_vlans_list(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session, code=f"D-{_suffix()}")
    intersection = make_intersection(db_session, f"B4-VL-{_suffix()}", "VLAN 路口")
    network = make_network(db_session, intersection, domain, vlan_id=325)
    pool = make_pool(db_session, domain, cidr="10.94.0.0/24", code=f"P-{_suffix()}")
    make_subnet(db_session, network, pool, cidr="10.94.0.0/28")
    db_session.flush()

    response = api.get(f"{API}/vlans", params={"network_domain_id": str(domain.id)})
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["vlan_id"] == 325
    assert item["intersection"]["code"] == intersection.code
    assert item["subnet_count"] == 1


def test_devices_list_and_detail(db_session: Session, api: TestClient) -> None:
    intersection = make_intersection(db_session, f"B4-DEV-{_suffix()}", "设备路口")
    domain = make_domain(db_session, code=f"D-{_suffix()}")
    pool = make_pool(db_session, domain, cidr="10.95.0.0/24", code=f"P-{_suffix()}")
    network = make_network(db_session, intersection, domain, vlan_id=326)
    subnet = make_subnet(db_session, network, pool, cidr="10.95.0.0/28")
    device_type = make_device_type(db_session)
    device = make_device(db_session, intersection, device_type, code="DEV-B4-3")
    db_session.add(
        DeviceIp(device_id=device.id, subnet_id=subnet.id, ip_address="10.95.0.12", binding_status="ACTIVE")
    )
    db_session.flush()

    response = api.get(f"{API}/devices", params={"intersection_id": str(intersection.id)})
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["ip_address"] == "10.95.0.12"
    assert data["items"][0]["device_type"]["code"] == "SIGNAL"

    detail = api.get(f"{API}/devices/{device.id}")
    assert detail.status_code == 200
    assert detail.json()["bindings"][0]["subnet"]["cidr"] == "10.95.0.0/28"


def test_global_search_groups(db_session: Session, api: TestClient) -> None:
    token = _suffix()
    intersection = make_intersection(db_session, f"B4-SEARCH-{token}", f"搜索路口 {token}")
    domain = make_domain(db_session, code=f"D-{token}")
    pool = make_pool(db_session, domain, cidr="10.96.0.0/24", code=f"P-{token}")
    network = make_network(db_session, intersection, domain, vlan_id=327)
    subnet = make_subnet(db_session, network, pool, cidr="10.96.0.0/28")
    device_type = make_device_type(db_session)
    device = make_device(db_session, intersection, device_type, code=f"SEARCHDEV-{token}")
    db_session.add(DeviceIp(device_id=device.id, subnet_id=subnet.id, ip_address="10.96.0.13"))
    db_session.flush()

    by_device = api.get(f"{API}/search", params={"q": f"SEARCHDEV-{token}"}).json()
    assert by_device["devices"][0]["id"] == str(device.id)

    by_ip = api.get(f"{API}/search", params={"q": "10.96.0"}).json()
    assert any(item["ip_address"] == "10.96.0.13" for item in by_ip["ip_bindings"])
    assert any(item["cidr"] == "10.96.0.0/28" for item in by_ip["subnets"])

    by_intersection = api.get(f"{API}/search", params={"q": token}).json()
    assert any(item["code"] == intersection.code for item in by_intersection["intersections"])


def test_dashboard_summary(api: TestClient) -> None:
    response = api.get(f"{API}/dashboard/summary")
    assert response.status_code == 200
    data = response.json()
    for key in ("intersections", "networks", "subnets", "devices", "vlans", "pools"):
        assert isinstance(data[key]["total"], int)
        assert isinstance(data[key]["by_status"], dict)
    assert isinstance(data["pools"]["top_usage"], list)
    assert isinstance(data["recent_subnets"], list)
