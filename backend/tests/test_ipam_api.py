"""IPAM 接口测试：规划预览、提交、Sub 扩容与实施确认。"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app
from app.models import Subnet
from tests.db_helpers import make_domain, make_intersection, make_pool

API = "/api/v1"


@pytest.fixture
def api(db_session: Session):
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _plan_body(intersection_id, domain_id, pool_id, **overrides) -> dict:
    body = {
        "intersection_id": str(intersection_id),
        "network_domain_id": str(domain_id),
        "pool_id": str(pool_id),
        "device_count": 5,
    }
    body.update(overrides)
    return body


def test_plan_preview_api(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.30.0.0/24", code="POOL-API1")
    intersection = make_intersection(db_session, "TJ-2001", "接口预览路口")

    response = api.post(
        f"{API}/ipam/plan", json=_plan_body(intersection.id, domain.id, pool.id, device_count=60)
    )
    assert response.status_code == 200
    data = response.json()
    assert data["subnet"]["cidr"] == "10.30.0.0/25"
    assert data["subnet"]["gateway_ip"] == "10.30.0.1"
    assert data["vlan"]["vlan_id"] == 100
    assert data["planning"]["expected_devices"] == 72
    assert isinstance(data["warnings"], list)


def test_plan_device_counts_are_summed(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.31.0.0/24", code="POOL-API2")
    intersection = make_intersection(db_session, "TJ-2002", "按类型规划路口")

    response = api.post(
        f"{API}/ipam/plan",
        json=_plan_body(
            intersection.id,
            domain.id,
            pool.id,
            device_count=None,
            device_counts={"SIGNAL": 2, "CCTV": 15, "E_POLICE": 20},
        ),
    )
    assert response.status_code == 200
    assert response.json()["planning"]["device_count"] == 37


def test_plan_rejects_missing_device_count(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.32.0.0/24", code="POOL-API3")
    intersection = make_intersection(db_session, "TJ-2003", "参数缺失路口")
    body = _plan_body(intersection.id, domain.id, pool.id)
    body.pop("device_count")

    response = api.post(f"{API}/ipam/plan", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_plan_rejects_oversized_demand(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.33.0.0/16", code="POOL-API4")
    intersection = make_intersection(db_session, "TJ-2004", "超量需求路口")

    response = api.post(
        f"{API}/ipam/plan", json=_plan_body(intersection.id, domain.id, pool.id, device_count=500)
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IPAM_INSUFFICIENT_CAPACITY"


def test_commit_plan_api(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.34.0.0/24", code="POOL-API5")
    intersection = make_intersection(db_session, "TJ-2005", "提交规划路口")

    response = api.post(f"{API}/ipam/plan/commit", json=_plan_body(intersection.id, domain.id, pool.id))
    assert response.status_code == 200
    data = response.json()
    subnet_id = uuid.UUID(data["created"]["subnet_id"])
    subnet = db_session.get(Subnet, subnet_id)
    assert subnet is not None
    assert str(subnet.cidr) == "10.34.0.0/28"

    # 同一路口再次提交应被拒绝
    again = api.post(f"{API}/ipam/plan/commit", json=_plan_body(intersection.id, domain.id, pool.id))
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "IPAM_CONFLICT"


def test_supplement_and_activate_api(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.35.0.0/24", code="POOL-API6")
    intersection = make_intersection(db_session, "TJ-2006", "扩容接口路口")

    committed = api.post(
        f"{API}/ipam/plan/commit", json=_plan_body(intersection.id, domain.id, pool.id)
    ).json()
    subnet = db_session.get(Subnet, uuid.UUID(committed["created"]["subnet_id"]))
    subnet.allocated_count = subnet.usable_count - subnet.reserved_count
    db_session.flush()

    preview = api.post(
        f"{API}/subnets/{subnet.id}/supplements",
        params={"dry_run": "true"},
        json={"device_count": 5, "reason": "新增电子警察"},
    )
    assert preview.status_code == 200
    assert preview.json()["dry_run"] is True
    assert preview.json()["subnet"]["cidr"] == "10.35.0.16/28"
    assert db_session.query(Subnet).filter_by(subnet_type="SUB").count() == 0

    created = api.post(
        f"{API}/subnets/{subnet.id}/supplements",
        json={"device_count": 5, "reason": "新增电子警察", "created_by": "tester"},
    )
    assert created.status_code == 200
    created_data = created.json()
    assert created_data["created"]["status"] == "PENDING_NETWORK"
    assert created_data["vlan"]["vlan_id"] == 100

    sub_id = uuid.UUID(created_data["created"]["subnet_id"])
    activated = api.post(f"{API}/subnets/{sub_id}/activate", json={"operator": "tester"})
    assert activated.status_code == 200
    assert activated.json()["status"] == "ACTIVE"

    sub = db_session.get(Subnet, sub_id)
    assert sub.status == "ACTIVE"


def test_supplement_unknown_subnet_returns_404(api: TestClient) -> None:
    response = api.post(
        f"{API}/subnets/{uuid.uuid4()}/supplements",
        json={"device_count": 3, "reason": "未知地址段"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_supplement_when_capacity_sufficient_returns_conflict(db_session: Session, api: TestClient) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.36.0.0/24", code="POOL-API7")
    intersection = make_intersection(db_session, "TJ-2007", "容量充足接口路口")
    committed = api.post(
        f"{API}/ipam/plan/commit", json=_plan_body(intersection.id, domain.id, pool.id)
    ).json()

    response = api.post(
        f"{API}/subnets/{committed['created']['subnet_id']}/supplements",
        json={"device_count": 2, "reason": "容量充足"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IPAM_CONFLICT"
