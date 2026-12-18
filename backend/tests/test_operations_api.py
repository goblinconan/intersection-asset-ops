"""运营管理接口测试：审计日志筛选、系统参数维护与备份记录查询。"""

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
from app.models import AuditLog, BackupRecord, SystemConfig

API = "/api/v1"


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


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


def _make_log(db: Session, *, business_type: str, operation_type: str, reason: str) -> AuditLog:
    log = AuditLog(
        operator_name="tester",
        operation_type=operation_type,
        business_type=business_type,
        business_id=_suffix(),
        old_value={"status": "PLANNED"},
        new_value={"status": "ACTIVE"},
        operation_reason=reason,
    )
    db.add(log)
    db.flush()
    return log


def test_audit_logs_filter_by_business_and_operation(db_session: Session, api: TestClient) -> None:
    marker = f"B6-{_suffix()}"
    _make_log(db_session, business_type=marker, operation_type="EXPAND", reason="扩容")
    _make_log(db_session, business_type=marker, operation_type="CREATE", reason="新建")

    response = api.get(f"{API}/audit-logs", params={"business_type": marker, "operation_type": "EXPAND"})

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["operation_type"] == "EXPAND"
    assert data["items"][0]["operation_reason"] == "扩容"
    assert data["items"][0]["old_value"] == {"status": "PLANNED"}


def test_audit_logs_filter_by_operator_and_time(db_session: Session, api: TestClient) -> None:
    marker = f"B6-{_suffix()}"
    log = _make_log(db_session, business_type=marker, operation_type="UPDATE", reason="更新参数")
    log.operator_name = f"ops-{marker}"
    db_session.flush()

    hit = api.get(f"{API}/audit-logs", params={"business_type": marker, "operator": marker.lower()})
    assert hit.status_code == 200
    assert hit.json()["total"] == 1

    tomorrow = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    future = api.get(f"{API}/audit-logs", params={"business_type": marker, "started_at": tomorrow})
    assert future.status_code == 200
    assert future.json()["total"] == 0


def test_audit_logs_pagination(db_session: Session, api: TestClient) -> None:
    marker = f"B6-{_suffix()}"
    for index in range(3):
        _make_log(db_session, business_type=marker, operation_type="UPDATE", reason=f"第{index}条")

    response = api.get(f"{API}/audit-logs", params={"business_type": marker, "page": 2, "page_size": 2})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert data["pages"] == 2
    assert len(data["items"]) == 1


def test_viewer_cannot_read_audit_logs(viewer_api: TestClient) -> None:
    assert viewer_api.get(f"{API}/audit-logs").status_code == 403


def test_list_system_configs_contains_seeded_items(api: TestClient) -> None:
    response = api.get(f"{API}/system/configs")

    assert response.status_code == 200, response.text
    keys = {item["key"] for item in response.json()["items"]}
    assert "ipam.growth_rate" in keys
    assert "ipam.gateway_strategy" in keys


def test_update_system_config_writes_audit(db_session: Session, api: TestClient) -> None:
    key = f"test.number.{_suffix()}"
    db_session.add(
        SystemConfig(key=key, value=1, value_type="NUMBER", group_name="test", description="测试数值")
    )
    db_session.flush()

    response = api.patch(f"{API}/system/configs/{key}", json={"value": 2.5})

    assert response.status_code == 200, response.text
    assert response.json()["value"] == 2.5
    assert response.json()["updated_by"] == "local-dev"
    log = db_session.scalar(
        select(AuditLog).where(AuditLog.business_type == "system_config", AuditLog.business_id == key)
    )
    assert log is not None
    assert log.old_value == {"value": 1}


def test_update_system_config_rejects_wrong_type(db_session: Session, api: TestClient) -> None:
    key = f"test.int.{_suffix()}"
    db_session.add(SystemConfig(key=key, value=5, value_type="INT", group_name="test"))
    db_session.flush()

    response = api.patch(f"{API}/system/configs/{key}", json={"value": "五"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_update_system_config_rejects_readonly(db_session: Session, api: TestClient) -> None:
    key = f"test.readonly.{_suffix()}"
    db_session.add(SystemConfig(key=key, value=1, value_type="INT", group_name="test", editable=False))
    db_session.flush()

    response = api.patch(f"{API}/system/configs/{key}", json={"value": 2})

    assert response.status_code == 409
    assert "只读" in response.json()["error"]["message"]


def test_update_unknown_system_config(api: TestClient) -> None:
    response = api.patch(f"{API}/system/configs/not.exists.{_suffix()}", json={"value": 1})
    assert response.status_code == 404


def test_viewer_cannot_update_system_config(viewer_api: TestClient) -> None:
    assert viewer_api.get(f"{API}/system/configs").status_code == 403
    assert viewer_api.patch(f"{API}/system/configs/ipam.growth_rate", json={"value": 0.3}).status_code == 403


def test_list_and_get_backup_records(db_session: Session, api: TestClient) -> None:
    record = BackupRecord(
        backup_type="EXCEL_SNAPSHOT",
        status="SUCCESS",
        finished_at=datetime.now(UTC),
        size_bytes=1024,
        storage_path="/backup/b6.xlsx",
        triggered_by="ops-script",
    )
    db_session.add(record)
    db_session.flush()

    listing = api.get(f"{API}/system/backups", params={"backup_type": "EXCEL_SNAPSHOT"})

    assert listing.status_code == 200, listing.text
    assert listing.json()["total"] >= 1
    assert any(item["id"] == str(record.id) for item in listing.json()["items"])

    detail = api.get(f"{API}/system/backups/{record.id}")
    assert detail.status_code == 200
    assert detail.json()["storage_path"] == "/backup/b6.xlsx"


def test_get_unknown_backup_record(api: TestClient) -> None:
    assert api.get(f"{API}/system/backups/{uuid.uuid4()}").status_code == 404


def test_viewer_cannot_read_backup_records(viewer_api: TestClient) -> None:
    assert viewer_api.get(f"{API}/system/backups").status_code == 403
