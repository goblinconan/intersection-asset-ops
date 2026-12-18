"""P1 资产主数据接口测试：组织、区域、路口、机房、机柜、分类、型号与资产台账。"""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import Asset, AuditLog

API = "/api/v1"


@pytest.fixture
def api(db_session: Session):
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _client_for(db_session: Session, roles: set[str]) -> TestClient:
    user = UserContext(
        subject=f"test-{'-'.join(sorted(roles)).lower()}",
        username="tester",
        display_name="测试用户",
        email=None,
        roles=frozenset(roles),
        expires_at=0,
    )
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


@pytest.fixture
def viewer_api(db_session: Session):
    client = _client_for(db_session, {"VIEWER"})
    try:
        with client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def ops_api(db_session: Session):
    client = _client_for(db_session, {"OPS"})
    try:
        with client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _create_org(client: TestClient, *, code: str | None = None) -> dict:
    resp = client.post(
        f"{API}/orgs/organizations",
        json={"code": code or f"ORG-{_suffix()}", "name": "测试组织", "org_type": "GOV"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_region(client: TestClient, organization_id: str | None = None) -> dict:
    resp = client.post(
        f"{API}/orgs/regions",
        json={
            "code": f"REG-{_suffix()}",
            "name": "测试区域",
            "level": 3,
            "organization_id": organization_id,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_site(
    client: TestClient,
    *,
    region_id: str | None = None,
    organization_id: str | None = None,
) -> dict:
    resp = client.post(
        f"{API}/sites",
        json={
            "code": f"SITE-{_suffix()}",
            "name": "测试路口",
            "region_id": region_id,
            "organization_id": organization_id,
            "longitude": 117.201,
            "latitude": 39.101,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_category(client: TestClient) -> dict:
    resp = client.post(
        f"{API}/models/categories",
        json={"code": f"CAT-{_suffix()}", "name": "测试分类"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_model(client: TestClient, category_id: str | None = None) -> dict:
    marker = _suffix()
    resp = client.post(
        f"{API}/models",
        json={"vendor": f"V-{marker}", "model": f"M-{marker}", "category_id": category_id},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_asset(client: TestClient, **overrides) -> dict:
    payload = {
        "asset_no": f"AS-{_suffix()}",
        "name": "测试资产",
        "purchased_at": date(2026, 1, 1).isoformat(),
    }
    payload.update(overrides)
    resp = client.post(f"{API}/assets", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _transition(client: TestClient, asset_id: str, to_status: str, reason: str = "测试迁移"):
    return client.post(
        f"{API}/assets/{asset_id}/transitions",
        json={"to_status": to_status, "reason": reason},
    )


def _make_asset(db: Session, **overrides) -> Asset:
    """直接落库构造资产，用于需要切换请求角色的用例。"""
    asset = Asset(asset_no=f"AS-{_suffix()}", name="数据库资产", status="DRAFT")
    for key, value in overrides.items():
        setattr(asset, key, value)
    db.add(asset)
    db.flush()
    return asset


def test_organization_and_region_crud(api: TestClient):
    org = _create_org(api)
    assert org["org_type"] == "GOV"
    assert org["status"] == "ACTIVE"

    duplicate = api.post(
        f"{API}/orgs/organizations",
        json={"code": org["code"], "name": "重复组织"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CONFLICT"

    region = _create_region(api, org["id"])
    assert region["organization_id"] == org["id"]
    assert region["organization_name"] == "测试组织"

    options = api.get(f"{API}/orgs/options")
    assert options.status_code == 200
    assert options.json()["regions"]

    updated = api.patch(
        f"{API}/orgs/organizations/{org['id']}",
        json={"name": "更名后的组织", "status": "DISABLED"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "更名后的组织"
    assert updated.json()["status"] == "DISABLED"

    listing = api.get(f"{API}/orgs/organizations", params={"keyword": org["code"]})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    summary = api.get(f"{API}/orgs/summary")
    assert summary.status_code == 200
    assert summary.json()["organizations"] >= 1


def test_region_reference_missing_returns_404(api: TestClient):
    resp = api.post(
        f"{API}/orgs/regions",
        json={"code": f"REG-{_suffix()}", "name": "孤立区域", "organization_id": str(uuid.uuid4())},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_site_rooms_and_racks(api: TestClient):
    region = _create_region(api)
    site = _create_site(api, region_id=region["id"])
    assert site["region_name"] == region["name"]
    assert site["longitude"] == pytest.approx(117.201)

    duplicate = api.post(f"{API}/sites", json={"code": site["code"], "name": "重复路口"})
    assert duplicate.status_code == 409

    room = api.post(
        f"{API}/sites/{site['id']}/rooms",
        json={"room_code": "R-01", "name": "一号机房", "floor": "1F"},
    )
    assert room.status_code == 201, room.text

    duplicate_room = api.post(f"{API}/sites/{site['id']}/rooms", json={"room_code": "R-01"})
    assert duplicate_room.status_code == 409

    rack = api.post(
        f"{API}/sites/{site['id']}/rooms/{room.json()['id']}/racks",
        json={"rack_code": "RK-01", "u_height": 42},
    )
    assert rack.status_code == 201, rack.text

    detail = api.get(f"{API}/sites/{site['id']}")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["room_count"] == 1
    assert payload["rooms"][0]["room_code"] == "R-01"
    assert payload["rooms"][0]["racks"][0]["rack_code"] == "RK-01"

    rooms = api.get(f"{API}/sites/{site['id']}/rooms")
    assert rooms.status_code == 200
    assert len(rooms.json()) == 1

    options = api.get(f"{API}/sites/options")
    assert options.status_code == 200
    assert any(item["id"] == site["id"] for item in options.json())

    missing_site = api.get(f"{API}/sites/{uuid.uuid4()}")
    assert missing_site.status_code == 404


def test_categories_and_models(api: TestClient):
    category = _create_category(api)
    duplicate = api.post(f"{API}/models/categories", json={"code": category["code"], "name": "重复分类"})
    assert duplicate.status_code == 409

    model = _create_model(api, category["id"])
    assert model["category_name"] == category["name"]

    duplicate_model = api.post(
        f"{API}/models",
        json={"vendor": model["vendor"], "model": model["model"]},
    )
    assert duplicate_model.status_code == 409

    updated = api.patch(f"{API}/models/categories/{category['id']}", json={"name": "分类改名"})
    assert updated.status_code == 200
    assert updated.json()["name"] == "分类改名"

    listing = api.get(f"{API}/models", params={"category_id": category["id"]})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    bad_category = api.post(
        f"{API}/models",
        json={"vendor": "V-X", "model": "M-X", "category_id": str(uuid.uuid4())},
    )
    assert bad_category.status_code == 404

    options = api.get(f"{API}/models/options")
    assert options.status_code == 200
    assert options.json()["categories"] and options.json()["models"]


def test_asset_lifecycle_assign_and_return(api: TestClient):
    org = _create_org(api)
    site = _create_site(api, organization_id=org["id"])
    category = _create_category(api)
    model = _create_model(api, category["id"])
    asset = _create_asset(
        api,
        site_id=site["id"],
        category_id=category["id"],
        model_id=model["id"],
        organization_id=org["id"],
        serial_no="SN-0001",
    )
    assert asset["status"] == "DRAFT"
    assert asset["site_name"] == site["name"]
    assert asset["allowed_transitions"] == ["REGISTERED"]
    assert asset["events"][0]["event_type"] == "CREATE"

    duplicate = api.post(f"{API}/assets", json={"asset_no": asset["asset_no"], "name": "重复资产"})
    assert duplicate.status_code == 409

    illegal = _transition(api, asset["id"], "ACTIVE")
    assert illegal.status_code == 422
    assert illegal.json()["error"]["code"] == "VALIDATION_ERROR"

    step = _transition(api, asset["id"], "REGISTERED", "验收入库")
    assert step.status_code == 200, step.text
    assert step.json()["status"] == "REGISTERED"

    assign_too_early = api.post(f"{API}/assets/{asset['id']}/assign", json={"custodian": "张三"})
    assert assign_too_early.status_code == 422

    step = _transition(api, asset["id"], "IN_STOCK", "进入库存")
    assert step.status_code == 200

    assigned = api.post(
        f"{API}/assets/{asset['id']}/assign",
        json={"org_id": org["id"], "custodian": "张三", "note": "现场领用"},
    )
    assert assigned.status_code == 200, assigned.text
    payload = assigned.json()
    assert payload["status"] == "ASSIGNED"
    assert payload["custodian"] == "张三"
    assert payload["assignments"][0]["status"] == "ACTIVE"

    assign_again = api.post(f"{API}/assets/{asset['id']}/assign", json={"custodian": "李四"})
    assert assign_again.status_code == 422

    returned = api.post(f"{API}/assets/{asset['id']}/return", json={"note": "归还入库"})
    assert returned.status_code == 200, returned.text
    payload = returned.json()
    assert payload["status"] == "IN_STOCK"
    assert payload["assignments"][0]["status"] == "RETURNED"
    assert payload["assignments"][0]["returned_at"] is not None

    install = _transition(api, asset["id"], "INSTALLING", "上架安装")
    assert install.status_code == 200
    active = _transition(api, asset["id"], "ACTIVE", "通电验收")
    assert active.status_code == 200
    assert active.json()["installed_at"] is not None

    event_types = [event["event_type"] for event in active.json()["events"]]
    assert event_types.count("TRANSITION") == 4
    assert "ASSIGN" in event_types and "RETURN" in event_types


def test_asset_audit_records(api: TestClient, db_session: Session):
    asset = _create_asset(api)
    _transition(api, asset["id"], "REGISTERED", "建档")

    rows = db_session.scalars(
        select(AuditLog).where(AuditLog.business_type == "asset.asset", AuditLog.business_id == asset["id"])
    ).all()
    operations = {row.operation_type for row in rows}
    assert {"CREATE", "TRANSITION"} <= operations


def test_asset_list_filters_and_pagination(api: TestClient):
    site = _create_site(api)
    first = _create_asset(api, site_id=site["id"])
    second = _create_asset(api, site_id=site["id"])
    _transition(api, second["id"], "REGISTERED")

    by_site = api.get(f"{API}/assets", params={"site_id": site["id"], "page_size": 1})
    assert by_site.status_code == 200
    assert by_site.json()["total"] == 2
    assert len(by_site.json()["items"]) == 1

    by_status = api.get(f"{API}/assets", params={"site_id": site["id"], "status": "REGISTERED"})
    assert by_status.json()["total"] == 1
    assert by_status.json()["items"][0]["id"] == second["id"]

    by_keyword = api.get(f"{API}/assets", params={"keyword": first["asset_no"]})
    assert by_keyword.json()["total"] == 1

    summary = api.get(f"{API}/assets/summary")
    assert summary.status_code == 200
    assert summary.json()["by_status"]["REGISTERED"] >= 1

    options = api.get(f"{API}/assets/options", params={"status": "REGISTERED"})
    assert options.status_code == 200
    assert all(item["status"] == "REGISTERED" for item in options.json())


def test_viewer_can_read_but_not_write(db_session: Session, viewer_api: TestClient):
    asset = _make_asset(db_session)

    read = viewer_api.get(f"{API}/orgs/organizations")
    assert read.status_code == 200

    write = viewer_api.post(
        f"{API}/orgs/organizations", json={"code": f"ORG-{_suffix()}", "name": "越权组织"}
    )
    assert write.status_code == 403
    assert write.json()["error"]["code"] == "FORBIDDEN"

    forbidden_transition = viewer_api.post(
        f"{API}/assets/{asset.id}/transitions",
        json={"to_status": "REGISTERED", "reason": "越权迁移"},
    )
    assert forbidden_transition.status_code == 403


def test_ops_can_transition_but_not_create_site(db_session: Session, ops_api: TestClient):
    asset = _make_asset(db_session)
    allowed = ops_api.post(
        f"{API}/assets/{asset.id}/transitions",
        json={"to_status": "REGISTERED", "reason": "运维登记"},
    )
    assert allowed.status_code == 200, allowed.text

    denied = ops_api.post(f"{API}/sites", json={"code": f"SITE-{_suffix()}", "name": "越权路口"})
    assert denied.status_code == 403
