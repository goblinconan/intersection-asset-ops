"""P3 监控与工单接口测试：监控源、映射、快照、告警流转与工单状态机。"""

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
from app.models import Asset, AuditLog, MonitorAlert, MonitorSource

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


def _source(api: TestClient, **overrides) -> dict:
    payload = {
        "code": f"SRC-{_suffix()}",
        "name": "测试监控源",
        "source_type": "MANUAL",
    }
    payload.update(overrides)
    resp = api.post(f"{API}/monitoring/sources", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _asset(db: Session) -> Asset:
    asset = Asset(asset_no=f"AS-{_suffix()}", name="监控测试资产", status="DRAFT")
    db.add(asset)
    db.flush()
    return asset


def _alert(api: TestClient, source_id: str, **overrides) -> dict:
    payload = {
        "source_id": source_id,
        "external_id": f"AL-{_suffix()}",
        "title": "设备离线",
        "severity": "HIGH",
    }
    payload.update(overrides)
    resp = api.post(f"{API}/alerts", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()["alert"]


def test_source_crud_options_and_audit(api: TestClient, db_session: Session):
    created = _source(api, endpoint="https://monitor.example/api")
    assert created["status"] == "ACTIVE"
    assert created["mapping_count"] == 0

    duplicate = api.post(
        f"{API}/monitoring/sources",
        json={"code": created["code"], "name": "重复监控源", "source_type": "MANUAL"},
    )
    assert duplicate.status_code == 409

    options = api.get(f"{API}/monitoring/sources/options")
    assert options.status_code == 200
    assert any(item["code"] == created["code"] for item in options.json())

    updated = api.patch(
        f"{API}/monitoring/sources/{created['id']}",
        json={"name": "人工监控源", "status": "DISABLED"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "人工监控源"
    assert updated.json()["status"] == "DISABLED"

    listing = api.get(f"{API}/monitoring/sources", params={"keyword": created["code"]})
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["code"] == created["code"]

    summary = api.get(f"{API}/monitoring/summary")
    assert summary.status_code == 200
    assert summary.json()["sources"] >= 1

    logs = db_session.scalars(
        select(AuditLog).where(AuditLog.business_type == "monitoring.source")
    ).all()
    assert any(log.business_id == created["id"] for log in logs)


def test_viewer_read_only(viewer_api: TestClient):
    assert viewer_api.get(f"{API}/monitoring/sources").status_code == 200
    assert viewer_api.get(f"{API}/alerts").status_code == 200
    assert viewer_api.get(f"{API}/work-orders").status_code == 200

    denied = viewer_api.post(
        f"{API}/monitoring/sources",
        json={"code": f"SRC-{_suffix()}", "name": "越权监控源", "source_type": "MANUAL"},
    )
    assert denied.status_code == 403

    denied_work_order = viewer_api.post(f"{API}/work-orders", json={"title": "越权工单"})
    assert denied_work_order.status_code == 403


def test_mapping_conflicts_and_snapshot_summary(api: TestClient, db_session: Session):
    source = _source(api, name="映射监控源")
    other_source = _source(api, name="第二监控源")
    asset = _asset(db_session)
    other_asset = _asset(db_session)
    external_id = f"EXT-{_suffix()}"

    created = api.post(
        f"{API}/monitoring/mappings",
        json={"asset_id": str(asset.id), "source_id": source["id"], "external_id": external_id},
    )
    assert created.status_code == 201, created.text
    assert created.json()["asset_no"] == asset.asset_no

    duplicate_external = api.post(
        f"{API}/monitoring/mappings",
        json={
            "asset_id": str(other_asset.id),
            "source_id": source["id"],
            "external_id": external_id,
        },
    )
    assert duplicate_external.status_code == 409

    duplicate_asset = api.post(
        f"{API}/monitoring/mappings",
        json={
            "asset_id": str(asset.id),
            "source_id": source["id"],
            "external_id": f"EXT-{_suffix()}",
        },
    )
    assert duplicate_asset.status_code == 409

    allowed = api.post(
        f"{API}/monitoring/mappings",
        json={
            "asset_id": str(asset.id),
            "source_id": other_source["id"],
            "external_id": f"EXT-{_suffix()}",
        },
    )
    assert allowed.status_code == 201, allowed.text

    listing = api.get(f"{API}/monitoring/mappings", params={"source_id": source["id"]})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    disabled = api.patch(
        f"{API}/monitoring/mappings/{created.json()['id']}", json={"status": "DISABLED"}
    )
    assert disabled.status_code == 200
    assert disabled.json()["status"] == "DISABLED"

    checked_at = datetime.now(UTC)
    online = api.post(
        f"{API}/monitoring/snapshots",
        json={
            "asset_id": str(asset.id),
            "source_id": source["id"],
            "state": "ONLINE",
            "checked_at": (checked_at - timedelta(minutes=5)).isoformat(),
            "latency_ms": 12,
        },
    )
    assert online.status_code == 201, online.text
    offline = api.post(
        f"{API}/monitoring/snapshots",
        json={
            "asset_id": str(asset.id),
            "source_id": source["id"],
            "state": "OFFLINE",
            "checked_at": checked_at.isoformat(),
            "message": "探测超时",
        },
    )
    assert offline.status_code == 201, offline.text

    snapshots = api.get(
        f"{API}/monitoring/snapshots", params={"asset_id": str(asset.id), "state": "OFFLINE"}
    )
    assert snapshots.json()["total"] == 1

    summary = api.get(f"{API}/monitoring/summary").json()
    assert summary["mappings"] >= 2
    assert summary["snapshots"] >= 2
    assert summary["devices"]["total"] >= 1
    assert summary["devices"]["OFFLINE"] >= 1


def test_alert_upsert_ack_resolve_and_reopen(api: TestClient, db_session: Session):
    source = _source(api, name="告警监控源")
    asset = _asset(db_session)
    external_id = f"AL-{_suffix()}"
    payload = {
        "source_id": source["id"],
        "asset_id": str(asset.id),
        "external_id": external_id,
        "title": "信号机离线",
        "severity": "CRITICAL",
    }

    first = api.post(f"{API}/alerts", json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True
    alert = first.json()["alert"]
    assert alert["status"] == "OPEN"

    second = api.post(f"{API}/alerts", json=payload)
    assert second.json()["created"] is False
    assert second.json()["alert"]["id"] == alert["id"]

    listing = api.get(f"{API}/alerts", params={"keyword": external_id})
    assert listing.json()["total"] == 1

    acknowledged = api.post(f"{API}/alerts/{alert['id']}/acknowledge")
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["status"] == "ACKNOWLEDGED"
    assert acknowledged.json()["acknowledged_by"] == "local-dev"

    repeated_ack = api.post(f"{API}/alerts/{alert['id']}/acknowledge")
    assert repeated_ack.status_code == 409

    resolved = api.post(f"{API}/alerts/{alert['id']}/resolve", json={"note": "现场恢复"})
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "RESOLVED"
    assert resolved.json()["resolved_at"] is not None

    reopened = api.post(f"{API}/alerts", json=payload)
    assert reopened.json()["created"] is False
    assert reopened.json()["alert"]["status"] == "OPEN"

    summary = api.get(f"{API}/alerts/summary")
    assert summary.status_code == 200
    assert summary.json()["total"] >= 1


def test_alert_to_work_order_and_duplicate(api: TestClient, db_session: Session):
    source = _source(api, name="转单监控源")
    asset = _asset(db_session)
    alert = _alert(
        api,
        source["id"],
        asset_id=str(asset.id),
        title="交换机端口中断",
        severity="HIGH",
    )

    converted = api.post(
        f"{API}/alerts/{alert['id']}/work-order",
        json={"priority": "URGENT", "assignee": "ops-1"},
    )
    assert converted.status_code == 200, converted.text
    body = converted.json()
    assert body["alert"]["status"] == "ACKNOWLEDGED"
    assert body["alert"]["work_order_id"] == body["work_order"]["id"]
    assert body["work_order"]["work_order_type"] == "FAULT"
    assert body["work_order"]["priority"] == "URGENT"
    assert body["work_order"]["assignee"] == "ops-1"
    assert len(body["work_order"]["incidents"]) == 1

    repeated = api.post(f"{API}/alerts/{alert['id']}/work-order", json={})
    assert repeated.status_code == 409

    detail = api.get(f"{API}/alerts/{alert['id']}")
    assert detail.status_code == 200
    assert detail.json()["asset_id"] == str(asset.id)


def test_work_order_state_machine(api: TestClient, db_session: Session):
    asset = _asset(db_session)
    created = api.post(
        f"{API}/work-orders",
        json={
            "title": "机房巡检",
            "work_order_type": "INSPECTION",
            "priority": "LOW",
            "asset_id": str(asset.id),
            "due_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    work_order = created.json()
    assert work_order["code"].startswith("WO-")
    assert work_order["status"] == "OPEN"
    assert work_order["reporter"] == "local-dev"

    missing_assignee = api.post(
        f"{API}/work-orders/{work_order['id']}/transitions", json={"status": "ASSIGNED"}
    )
    assert missing_assignee.status_code == 422

    assigned = api.post(
        f"{API}/work-orders/{work_order['id']}/transitions",
        json={"status": "ASSIGNED", "assignee": "ops-1"},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "ASSIGNED"

    in_progress = api.post(
        f"{API}/work-orders/{work_order['id']}/transitions", json={"status": "IN_PROGRESS"}
    )
    assert in_progress.status_code == 200

    pending = api.post(
        f"{API}/work-orders/{work_order['id']}/transitions", json={"status": "PENDING_VERIFY"}
    )
    assert pending.status_code == 200

    missing_resolution = api.post(
        f"{API}/work-orders/{work_order['id']}/transitions", json={"status": "CLOSED"}
    )
    assert missing_resolution.status_code == 422

    closed = api.post(
        f"{API}/work-orders/{work_order['id']}/transitions",
        json={"status": "CLOSED", "resolution": "巡检完成，无异常"},
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "CLOSED"
    assert closed.json()["closed_at"] is not None

    invalid = api.post(
        f"{API}/work-orders/{work_order['id']}/transitions", json={"status": "IN_PROGRESS"}
    )
    assert invalid.status_code == 422

    second = api.post(f"{API}/work-orders", json={"title": "临时工单"}).json()
    cancelled = api.post(
        f"{API}/work-orders/{second['id']}/transitions", json={"status": "CANCELLED"}
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    cancelled_assign = api.post(
        f"{API}/work-orders/{second['id']}/transitions",
        json={"status": "ASSIGNED", "assignee": "ops-2"},
    )
    assert cancelled_assign.status_code == 422

    listing = api.get(f"{API}/work-orders", params={"status": "CLOSED"})
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1

    summary = api.get(f"{API}/work-orders/summary")
    assert summary.status_code == 200
    assert summary.json()["by_status"]["CLOSED"] >= 1


def test_ops_roles_boundaries(ops_api: TestClient, db_session: Session):
    source = MonitorSource(code=f"SRC-{_suffix()}", name="权限监控源", source_type="MANUAL")
    db_session.add(source)
    db_session.flush()
    alert = MonitorAlert(
        source_id=source.id,
        external_id=f"AL-{_suffix()}",
        title="权限测试告警",
        severity="HIGH",
        status="OPEN",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(alert)
    db_session.flush()
    asset = _asset(db_session)

    denied_source = ops_api.post(
        f"{API}/monitoring/sources",
        json={"code": f"SRC-{_suffix()}", "name": "运维建源", "source_type": "MANUAL"},
    )
    assert denied_source.status_code == 403

    denied_work_order = ops_api.post(f"{API}/work-orders", json={"title": "运维建单"})
    assert denied_work_order.status_code == 403

    snapshot = ops_api.post(
        f"{API}/monitoring/snapshots",
        json={"asset_id": str(asset.id), "source_id": str(source.id), "state": "ONLINE"},
    )
    assert snapshot.status_code == 201, snapshot.text

    acknowledged = ops_api.post(f"{API}/alerts/{alert.id}/acknowledge")
    assert acknowledged.status_code == 200

    assert ops_api.get(f"{API}/work-orders").status_code == 200
