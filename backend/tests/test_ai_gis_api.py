"""P5 智能辅助与 GIS 接口测试：规则生成、建议处置、RBAC 与总览。"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import (
    Asset,
    AuditLog,
    MonitorAlert,
    MonitorSource,
    MonitorStatusSnapshot,
    Site,
    SparePart,
    StockItem,
    WorkOrder,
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


def _seed_risk_data(db: Session) -> dict:
    suffix = _suffix()
    site = Site(
        code=f"SITE-{suffix}",
        name=f"风险站点{suffix}",
        status="ACTIVE",
        longitude=117.201,
        latitude=39.101,
    )
    db.add(site)
    db.flush()

    asset = Asset(
        asset_no=f"AS-{suffix}",
        name=f"离线信号机{suffix}",
        status="ACTIVE",
        site_id=site.id,
    )
    db.add(asset)
    db.flush()

    source = db.scalar(select(MonitorSource).where(MonitorSource.code == "MANUAL"))
    if source is None:
        source = MonitorSource(code="MANUAL", name="人工上报", source_type="MANUAL")
        db.add(source)
        db.flush()

    db.add(
        MonitorStatusSnapshot(
            asset_id=asset.id,
            source_id=source.id,
            state="OFFLINE",
            checked_at=datetime.now(UTC),
            message="探测超时",
        )
    )
    alert = MonitorAlert(
        source_id=source.id,
        asset_id=asset.id,
        external_id=f"AL-{suffix}",
        title=f"端口中断{suffix}",
        severity="HIGH",
        status="OPEN",
        occurred_at=datetime.now(UTC),
    )
    db.add(alert)

    part = SparePart(
        code=f"PART-{suffix}",
        name=f"缺货备件{suffix}",
        category="光模块",
        unit="个",
        min_stock=10,
        status="ACTIVE",
    )
    db.add(part)
    db.flush()

    order = WorkOrder(
        code=f"WO-{suffix}",
        asset_id=asset.id,
        title=f"逾期工单{suffix}",
        work_order_type="FAULT",
        priority="HIGH",
        status="OPEN",
        due_at=datetime.now(UTC) - timedelta(days=1),
    )
    db.add(order)
    db.flush()
    return {
        "suffix": suffix,
        "site": site,
        "asset": asset,
        "source": source,
        "part": part,
        "order": order,
        "alert": alert,
    }


def test_generate_recommendations_and_handle(api: TestClient, db_session: Session):
    data = _seed_risk_data(db_session)
    suffix = data["suffix"]

    generated = api.post(f"{API}/ai/recommendations/generate")
    assert generated.status_code == 200, generated.text
    body = generated.json()
    assert body["active"] >= 4
    assert body["created"] >= 4

    listing = api.get(f"{API}/ai/recommendations", params={"keyword": suffix})
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert listing.json()["total"] >= 4
    rules = {item["rule_code"] for item in items}
    assert {
        "OFFLINE_ASSET",
        "UNRESOLVED_ALERT",
        "LOW_STOCK_PART",
        "OVERDUE_WORK_ORDER",
    }.issubset(rules)

    offline = next(item for item in items if item["rule_code"] == "OFFLINE_ASSET")
    assert offline["category"] == "DEVICE"
    assert offline["evidence"]["asset_no"] == data["asset"].asset_no

    again = api.post(f"{API}/ai/recommendations/generate")
    assert again.status_code == 200
    assert again.json()["created"] == 0
    assert again.json()["updated"] >= 4

    acknowledged = api.patch(
        f"{API}/ai/recommendations/{offline['id']}", json={"status": "ACKNOWLEDGED"}
    )
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["status"] == "ACKNOWLEDGED"
    assert acknowledged.json()["handled_by"] == "local-dev"

    dismissed = api.patch(
        f"{API}/ai/recommendations/{offline['id']}", json={"status": "DISMISSED"}
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "DISMISSED"

    repeated = api.patch(
        f"{API}/ai/recommendations/{offline['id']}", json={"status": "ACKNOWLEDGED"}
    )
    assert repeated.status_code == 409

    summary = api.get(f"{API}/ai/recommendations/summary")
    assert summary.status_code == 200
    assert summary.json()["total"] >= 4

    logs = db_session.scalars(
        select(AuditLog).where(AuditLog.business_type == "ai.recommendation")
    ).all()
    assert logs


def test_recommendations_auto_resolve(api: TestClient, db_session: Session):
    data = _seed_risk_data(db_session)
    suffix = data["suffix"]

    api.post(f"{API}/ai/recommendations/generate")
    open_items = api.get(
        f"{API}/ai/recommendations", params={"keyword": suffix, "status": "NEW"}
    ).json()
    assert open_items["total"] >= 4

    db_session.add(
        MonitorStatusSnapshot(
            asset_id=data["asset"].id,
            source_id=data["source"].id,
            state="ONLINE",
            checked_at=datetime.now(UTC) + timedelta(seconds=5),
        )
    )
    data["alert"].status = "RESOLVED"
    data["alert"].resolved_at = datetime.now(UTC)
    data["order"].status = "CLOSED"
    data["order"].closed_at = datetime.now(UTC)
    db_session.add(
        StockItem(
            part_id=data["part"].id,
            warehouse_id=_warehouse_id(db_session),
            quantity=10,
        )
    )
    db_session.flush()

    generated = api.post(f"{API}/ai/recommendations/generate")
    assert generated.status_code == 200
    assert generated.json()["resolved"] >= 4

    resolved = api.get(
        f"{API}/ai/recommendations", params={"keyword": suffix, "status": "RESOLVED"}
    )
    assert resolved.status_code == 200
    assert resolved.json()["total"] >= 4


def _warehouse_id(db: Session):
    from app.models import Warehouse

    warehouse = db.scalar(select(Warehouse).where(Warehouse.code == "MAIN"))
    assert warehouse is not None
    return warehouse.id


def test_gis_overview(api: TestClient, db_session: Session):
    data = _seed_risk_data(db_session)
    overview = api.get(f"{API}/gis/overview")
    assert overview.status_code == 200
    body = overview.json()
    assert body["summary"]["sites"] >= 1
    assert body["summary"]["assets"] >= 1
    assert "open_alerts" in body["summary"]

    site_item = next(item for item in body["sites"] if item["id"] == str(data["site"].id))
    assert site_item["longitude"] == pytest.approx(117.201)
    assert site_item["latitude"] == pytest.approx(39.101)
    assert site_item["asset_count"] >= 1
    assert site_item["offline_count"] >= 1


def test_viewer_read_only(viewer_api: TestClient):
    assert viewer_api.get(f"{API}/ai/recommendations").status_code == 200
    assert viewer_api.get(f"{API}/ai/recommendations/summary").status_code == 200
    assert viewer_api.get(f"{API}/gis/overview").status_code == 200

    denied_generate = viewer_api.post(f"{API}/ai/recommendations/generate")
    assert denied_generate.status_code == 403

    denied_handle = viewer_api.patch(
        f"{API}/ai/recommendations/{uuid.uuid4()}", json={"status": "DISMISSED"}
    )
    assert denied_handle.status_code == 403


def test_ops_can_generate(ops_api: TestClient):
    generated = ops_api.post(f"{API}/ai/recommendations/generate")
    assert generated.status_code == 200, generated.text

    missing = ops_api.patch(
        f"{API}/ai/recommendations/{uuid.uuid4()}", json={"status": "ACKNOWLEDGED"}
    )
    assert missing.status_code == 404
