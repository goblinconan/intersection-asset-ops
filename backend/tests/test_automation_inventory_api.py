"""P4 自动化与库存接口测试：审批流、RBAC、出入库与审计。"""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import AuditLog, AutomationExecution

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
def planner_api(db_session: Session):
    client = _client_for(db_session, {"PLANNER"})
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


@pytest.fixture
def approver_api(db_session: Session):
    client = _client_for(db_session, {"APPROVER"})
    try:
        with client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _template(api: TestClient, **overrides) -> dict:
    payload = {
        "code": f"TPL-{_suffix()}",
        "name": "配置下发模板",
        "action_type": "CONFIG_PUSH",
        "risk_level": "MEDIUM",
        "target_scope": "路口交换机",
        "content": "push vlan config",
    }
    payload.update(overrides)
    resp = api.post(f"{API}/automation/templates", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _execution(api: TestClient, template_id: str | None = None, **overrides) -> dict:
    payload = {"title": "下发 VLAN 配置"}
    if template_id:
        payload["template_id"] = template_id
    payload.update(overrides)
    resp = api.post(f"{API}/automation/executions", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _warehouse(api: TestClient, **overrides) -> dict:
    payload = {"code": f"WH-{_suffix()}", "name": "测试备件仓", "manager": "张三"}
    payload.update(overrides)
    resp = api.post(f"{API}/inventory/warehouses", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _part(api: TestClient, **overrides) -> dict:
    payload = {
        "code": f"PART-{_suffix()}",
        "name": "测试备件",
        "category": "光模块",
        "unit": "个",
        "min_stock": 5,
    }
    payload.update(overrides)
    resp = api.post(f"{API}/inventory/parts", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_template_crud_options_and_audit(api: TestClient, db_session: Session):
    created = _template(api)
    duplicate = api.post(
        f"{API}/automation/templates",
        json={"code": created["code"], "name": "重复模板", "action_type": "SCRIPT"},
    )
    assert duplicate.status_code == 409

    options = api.get(f"{API}/automation/templates/options")
    assert options.status_code == 200
    assert any(item["code"] == created["code"] for item in options.json())

    listing = api.get(
        f"{API}/automation/templates", params={"action_type": "CONFIG_PUSH", "keyword": created["code"]}
    )
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    updated = api.patch(
        f"{API}/automation/templates/{created['id']}",
        json={"risk_level": "HIGH", "status": "DISABLED"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["risk_level"] == "HIGH"
    assert updated.json()["status"] == "DISABLED"

    logs = db_session.scalars(
        select(AuditLog).where(AuditLog.business_type == "automation.template")
    ).all()
    assert any(log.business_id == created["id"] for log in logs)


def test_execution_approval_and_finish_flow(api: TestClient):
    template = _template(api, name="巡检模板", action_type="HEALTH_CHECK", risk_level="LOW")
    execution = _execution(api, template["id"])
    assert execution["status"] == "PENDING_APPROVAL"
    assert execution["code"].startswith("AE-")
    assert execution["requested_by"] == "local-dev"
    assert execution["template_code"] == template["code"]

    approved = api.post(f"{API}/automation/executions/{execution['id']}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["approved_by"] == "local-dev"
    assert approved.json()["approved_at"] is not None

    repeated_approve = api.post(f"{API}/automation/executions/{execution['id']}/approve")
    assert repeated_approve.status_code == 409

    started = api.post(f"{API}/automation/executions/{execution['id']}/start")
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "RUNNING"
    assert started.json()["executed_at"] is not None

    missing_result = api.post(
        f"{API}/automation/executions/{execution['id']}/finish", json={"status": "FAILED"}
    )
    assert missing_result.status_code == 422

    finished = api.post(
        f"{API}/automation/executions/{execution['id']}/finish",
        json={"status": "SUCCEEDED", "result": "巡检完成，指标正常"},
    )
    assert finished.status_code == 200, finished.text
    assert finished.json()["status"] == "SUCCEEDED"
    assert finished.json()["finished_at"] is not None

    repeated_finish = api.post(
        f"{API}/automation/executions/{execution['id']}/finish", json={"status": "SUCCEEDED"}
    )
    assert repeated_finish.status_code == 409

    pending = _execution(api, title="未审批执行")
    invalid_start = api.post(f"{API}/automation/executions/{pending['id']}/start")
    assert invalid_start.status_code == 409

    summary = api.get(f"{API}/automation/executions/summary")
    assert summary.status_code == 200
    assert summary.json()["total"] >= 2


def test_execution_reject_and_cancel(api: TestClient):
    rejected = _execution(api)
    resp = api.post(
        f"{API}/automation/executions/{rejected['id']}/reject", json={"note": "变更窗口不合适"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "REJECTED"
    assert resp.json()["result"] == "变更窗口不合适"

    approve_rejected = api.post(f"{API}/automation/executions/{rejected['id']}/approve")
    assert approve_rejected.status_code == 409

    cancelled = _execution(api)
    cancel = api.post(f"{API}/automation/executions/{cancelled['id']}/cancel")
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"

    start_cancelled = api.post(f"{API}/automation/executions/{cancelled['id']}/start")
    assert start_cancelled.status_code == 409


def test_approver_permissions(approver_api: TestClient, db_session: Session):
    execution = AutomationExecution(
        code=f"AE-{_suffix()}",
        title="审批权限测试",
        status="PENDING_APPROVAL",
        requested_by="planner",
    )
    db_session.add(execution)
    db_session.flush()

    denied_create = approver_api.post(
        f"{API}/automation/executions", json={"title": "审批人发起"}
    )
    assert denied_create.status_code == 403

    approved = approver_api.post(f"{API}/automation/executions/{execution.id}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["approved_by"] == "tester"

    denied_start = approver_api.post(f"{API}/automation/executions/{execution.id}/start")
    assert denied_start.status_code == 403


def test_ops_can_request_and_execute(ops_api: TestClient, db_session: Session):
    created = ops_api.post(
        f"{API}/automation/executions", json={"title": "运维发起执行"}
    )
    assert created.status_code == 201, created.text
    execution_id = created.json()["id"]

    denied_approve = ops_api.post(f"{API}/automation/executions/{execution_id}/approve")
    assert denied_approve.status_code == 403

    execution = db_session.get(AutomationExecution, uuid.UUID(execution_id))
    execution.status = "APPROVED"
    execution.approved_by = "approver"
    execution.approved_at = datetime.now(UTC)
    db_session.flush()

    started = ops_api.post(f"{API}/automation/executions/{execution_id}/start")
    assert started.status_code == 200, started.text

    finished = ops_api.post(
        f"{API}/automation/executions/{execution_id}/finish", json={"status": "SUCCEEDED"}
    )
    assert finished.status_code == 200, finished.text
    assert finished.json()["status"] == "SUCCEEDED"


def test_inventory_stock_flow(api: TestClient, db_session: Session):
    warehouse = _warehouse(api)
    duplicate = api.post(
        f"{API}/inventory/warehouses", json={"code": warehouse["code"], "name": "重复仓库"}
    )
    assert duplicate.status_code == 409

    part = _part(api, min_stock=20)
    duplicate_part = api.post(
        f"{API}/inventory/parts",
        json={"code": part["code"], "name": "重复备件", "category": "电源"},
    )
    assert duplicate_part.status_code == 409

    inbound = api.post(
        f"{API}/inventory/stock/inbound",
        json={"part_id": part["id"], "warehouse_id": warehouse["id"], "quantity": 5},
    )
    assert inbound.status_code == 201, inbound.text
    assert inbound.json()["after_quantity"] == 5

    inbound_again = api.post(
        f"{API}/inventory/stock/inbound",
        json={"part_id": part["id"], "warehouse_id": warehouse["id"], "quantity": 3},
    )
    assert inbound_again.json()["after_quantity"] == 8

    outbound = api.post(
        f"{API}/inventory/stock/outbound",
        json={"part_id": part["id"], "warehouse_id": warehouse["id"], "quantity": 2},
    )
    assert outbound.status_code == 201, outbound.text
    assert outbound.json()["after_quantity"] == 6

    oversell = api.post(
        f"{API}/inventory/stock/outbound",
        json={"part_id": part["id"], "warehouse_id": warehouse["id"], "quantity": 100},
    )
    assert oversell.status_code == 409

    adjust = api.post(
        f"{API}/inventory/stock/adjust",
        json={"part_id": part["id"], "warehouse_id": warehouse["id"], "quantity": 10},
    )
    assert adjust.status_code == 201, adjust.text
    assert adjust.json()["before_quantity"] == 6
    assert adjust.json()["after_quantity"] == 10
    assert adjust.json()["quantity"] == 4

    same_adjust = api.post(
        f"{API}/inventory/stock/adjust",
        json={"part_id": part["id"], "warehouse_id": warehouse["id"], "quantity": 10},
    )
    assert same_adjust.status_code == 409

    stock = api.get(f"{API}/inventory/stock-items", params={"part_id": part["id"]})
    assert stock.status_code == 200
    assert stock.json()["items"][0]["quantity"] == 10

    movements = api.get(f"{API}/inventory/movements", params={"part_id": part["id"]})
    assert movements.status_code == 200
    assert movements.json()["total"] == 4

    summary = api.get(f"{API}/inventory/summary")
    assert summary.status_code == 200
    assert summary.json()["total_quantity"] >= 10
    assert summary.json()["low_stock"] >= 1

    low_parts = api.get(f"{API}/inventory/parts", params={"low_stock": True, "keyword": part["code"]})
    assert low_parts.status_code == 200
    assert low_parts.json()["total"] == 1

    logs = db_session.scalars(
        select(AuditLog).where(AuditLog.business_type == "inventory.stock_movement")
    ).all()
    assert len(logs) >= 4


def test_planner_can_manage_but_not_move_stock(planner_api: TestClient):
    warehouse = _warehouse(planner_api)
    part = _part(planner_api)

    denied = planner_api.post(
        f"{API}/inventory/stock/inbound",
        json={"part_id": part["id"], "warehouse_id": warehouse["id"], "quantity": 1},
    )
    assert denied.status_code == 403

    denied_approve = planner_api.post(
        f"{API}/automation/executions/{uuid.uuid4()}/approve"
    )
    assert denied_approve.status_code == 403


def test_viewer_read_only(viewer_api: TestClient):
    for path in (
        "/inventory/summary",
        "/inventory/parts",
        "/inventory/warehouses",
        "/automation/executions",
        "/automation/templates",
    ):
        assert viewer_api.get(f"{API}{path}").status_code == 200

    denied = viewer_api.post(
        f"{API}/inventory/warehouses", json={"code": f"WH-{_suffix()}", "name": "越权仓库"}
    )
    assert denied.status_code == 403

    denied_execution = viewer_api.post(
        f"{API}/automation/executions", json={"title": "越权执行"}
    )
    assert denied_execution.status_code == 403
