"""P6 现场巡检接口测试：计划、任务执行、异常转工单、RBAC 与统计。"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import Asset, Site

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


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _seed_site_asset(db: Session) -> tuple[Site, Asset]:
    suffix = _suffix()
    site = Site(code=f"SITE-{suffix}", name=f"巡检站点{suffix}", status="ACTIVE")
    db.add(site)
    db.flush()
    asset = Asset(asset_no=f"AS-{suffix}", name=f"巡检资产{suffix}", status="ACTIVE", site_id=site.id)
    db.add(asset)
    db.flush()
    return site, asset


def _create_plan(api: TestClient, site: Site) -> dict:
    suffix = _suffix()
    response = api.post(
        f"{API}/inspection/plans",
        json={
            "name": f"月度巡检{suffix}",
            "description": "现场基础巡检",
            "scope_type": "SITE",
            "site_id": str(site.id),
            "interval_days": 30,
            "checklist": [
                {"key": "CABINET", "label": "机柜与线缆", "required": True},
                {"key": "POWER", "label": "供电与 UPS", "required": True},
                {"key": "ENV", "label": "环境卫生", "required": False},
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_task(api: TestClient, plan_id: str, *, assignee: str = "ops") -> dict:
    response = api.post(
        f"{API}/inspection/tasks",
        json={"plan_id": plan_id, "assignee": assignee},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_plan_and_task_flow(api: TestClient, db_session: Session):
    site, _ = _seed_site_asset(db_session)
    plan = _create_plan(api, site)

    assert plan["code"].startswith("PLAN-")
    assert plan["enabled"] is True
    assert len(plan["checklist"]) == 3
    assert plan["site_code"] == site.code

    listing = api.get(f"{API}/inspection/plans", params={"keyword": plan["code"]})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    renamed = api.patch(f"{API}/inspection/plans/{plan['id']}", json={"name": f"更新-{plan['name']}"})
    assert renamed.status_code == 200
    assert renamed.json()["name"].startswith("更新-")

    task = _create_task(api, plan["id"])
    assert task["status"] == "PLANNED"
    assert task["plan_id"] == plan["id"]
    assert [item["item_key"] for item in task["items"]] == ["CABINET", "POWER", "ENV"]
    assert all(item["result"] == "PENDING" for item in task["items"])

    started = api.post(f"{API}/inspection/tasks/{task['id']}/start", json={"assignee": "ops"})
    assert started.status_code == 200
    assert started.json()["status"] == "IN_PROGRESS"
    assert started.json()["started_at"] is not None

    incomplete = api.post(
        f"{API}/inspection/tasks/{task['id']}/complete",
        json={"items": [{"item_key": "CABINET", "result": "OK"}]},
    )
    assert incomplete.status_code == 422
    assert "POWER" in incomplete.json()["error"]["details"]["missing_items"]

    completed = api.post(
        f"{API}/inspection/tasks/{task['id']}/complete",
        json={
            "items": [
                {"item_key": "CABINET", "result": "OK"},
                {"item_key": "POWER", "result": "OK"},
                {"item_key": "ENV", "result": "SKIPPED"},
            ],
            "summary": "现场巡检无异常",
        },
    )
    assert completed.status_code == 200, completed.text
    body = completed.json()
    assert body["status"] == "COMPLETED"
    assert body["result"] == "NORMAL"
    assert body["completed_at"] is not None
    assert body["work_order_id"] is None


def test_abnormal_item_creates_work_order(api: TestClient, db_session: Session):
    site, _ = _seed_site_asset(db_session)
    plan = _create_plan(api, site)
    task = _create_task(api, plan["id"])
    api.post(f"{API}/inspection/tasks/{task['id']}/start", json={})

    completed = api.post(
        f"{API}/inspection/tasks/{task['id']}/complete",
        json={
            "items": [
                {"item_key": "CABINET", "result": "OK"},
                {"item_key": "POWER", "result": "ABNORMAL", "remark": "UPS 电池告警"},
                {"item_key": "ENV", "result": "OK"},
            ],
            "summary": "发现 UPS 电池异常",
            "create_work_order": True,
            "priority": "MEDIUM",
        },
    )
    assert completed.status_code == 200, completed.text
    body = completed.json()
    assert body["result"] == "ABNORMAL"
    assert body["work_order_id"] is not None
    assert body["work_order_code"].startswith("WO-")

    work_order = api.get(f"{API}/work-orders/{body['work_order_id']}")
    assert work_order.status_code == 200
    assert work_order.json()["work_order_type"] == "INSPECTION"
    assert work_order.json()["priority"] == "MEDIUM"
    assert "UPS 电池告警" in work_order.json()["description"]

    normal_task = _create_task(api, plan["id"])
    api.post(f"{API}/inspection/tasks/{normal_task['id']}/start", json={})
    rejected = api.post(
        f"{API}/inspection/tasks/{normal_task['id']}/complete",
        json={
            "items": [
                {"item_key": "CABINET", "result": "OK"},
                {"item_key": "POWER", "result": "OK"},
            ],
            "create_work_order": True,
        },
    )
    assert rejected.status_code == 422
    assert "无需转工单" in rejected.json()["error"]["message"]


def test_cancel_and_summary(api: TestClient, db_session: Session):
    site, _ = _seed_site_asset(db_session)
    plan = _create_plan(api, site)
    task = _create_task(api, plan["id"])

    cancelled = api.post(f"{API}/inspection/tasks/{task['id']}/cancel", json={"reason": "计划调整"})
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    again = api.post(f"{API}/inspection/tasks/{task['id']}/cancel", json={})
    assert again.status_code == 422

    summary = api.get(f"{API}/inspection/tasks/summary")
    assert summary.status_code == 200
    body = summary.json()
    assert body["total"] >= 1
    assert body["by_status"].get("CANCELLED", 0) >= 1
    assert "abnormal" in body and "pending" in body and "overdue" in body


def test_viewer_cannot_execute_inspection(api: TestClient, db_session: Session):
    site, _ = _seed_site_asset(db_session)
    plan = _create_plan(api, site)
    task = _create_task(api, plan["id"])

    viewer = _client_for(db_session, {"VIEWER"})
    try:
        with viewer:
            forbidden = viewer.post(f"{API}/inspection/tasks/{task['id']}/start", json={})
        assert forbidden.status_code == 403
        assert forbidden.json()["error"]["code"] == "FORBIDDEN"
    finally:
        app.dependency_overrides.clear()
