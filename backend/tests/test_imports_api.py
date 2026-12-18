"""B5 批量导入接口测试：模板、校验、错误报告、提交与回滚、角色守卫。"""

import uuid
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import AuditLog, Device, Intersection, Region
from app.services.imports.template import (
    DEVICE_HEADERS,
    DEVICE_SHEET,
    INTERSECTION_HEADERS,
    INTERSECTION_SHEET,
)
from tests.db_helpers import make_device, make_device_type, make_intersection

API = "/api/v1"
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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


def _suffix() -> str:
    return uuid.uuid4().hex[:6].upper()


def _region(db: Session) -> Region:
    region = Region(code=f"B5-{_suffix()}", name="B5 测试区", level=3)
    db.add(region)
    db.flush()
    return region


def _intersection_row(
    code: str,
    name: str,
    region: str | None = None,
    longitude: float | None = None,
    latitude: float | None = None,
    status: str | None = None,
    description: str | None = None,
) -> list:
    return [code, name, region, longitude, latitude, status, description]


def _device_row(
    intersection_code: str,
    device_code: str,
    name: str,
    type_code: str | None = "SIGNAL",
    manufacturer: str | None = None,
    model: str | None = None,
    serial: str | None = None,
    mac: str | None = None,
    status: str | None = None,
    description: str | None = None,
) -> list:
    return [
        intersection_code,
        device_code,
        name,
        type_code,
        manufacturer,
        model,
        serial,
        mac,
        status,
        description,
    ]


def _workbook(intersections: list[list], devices: list[list]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = INTERSECTION_SHEET
    sheet.append(INTERSECTION_HEADERS)
    for row in intersections:
        sheet.append(row)
    device_sheet = workbook.create_sheet(DEVICE_SHEET)
    device_sheet.append(DEVICE_HEADERS)
    for row in devices:
        device_sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _upload(client: TestClient, content: bytes, mode: str = "CREATE", name: str = "import.xlsx"):
    return client.post(
        f"{API}/imports",
        files={"file": (name, content, XLSX_MEDIA_TYPE)},
        data={"mode": mode},
    )


def test_template_download(api: TestClient) -> None:
    response = api.get(f"{API}/imports/template")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(XLSX_MEDIA_TYPE)
    workbook = load_workbook(BytesIO(response.content))
    assert {INTERSECTION_SHEET, DEVICE_SHEET, "填写说明"} <= set(workbook.sheetnames)
    assert [cell.value for cell in workbook[INTERSECTION_SHEET][1]] == INTERSECTION_HEADERS
    assert [cell.value for cell in workbook[DEVICE_SHEET][1]] == DEVICE_HEADERS


def test_create_import_commit(api: TestClient, db_session: Session) -> None:
    region = _region(db_session)
    make_device_type(db_session, "SIGNAL")
    code = f"B5-{_suffix()}"
    content = _workbook(
        [
            _intersection_row(
                code,
                "南京路测试路口",
                region.code,
                117.200123,
                39.116789,
                "PLANNING",
                "批量新建",
            )
        ],
        [
            _device_row(
                code,
                "SIGNAL-01",
                "东进口信号机",
                "SIGNAL",
                "海信",
                "XHJ-2000",
                "SN01",
                "aa:bb:cc:dd:ee:01",
            ),
            _device_row(code, "SIGNAL-02", "西进口信号机"),
        ],
    )

    uploaded = _upload(api, content)
    assert uploaded.status_code == 201
    job = uploaded.json()
    assert job["status"] == "READY"
    assert job["total_rows"] == 3
    assert job["valid_rows"] == 3
    assert job["error_rows"] == 0
    assert job["can_commit"] is True
    assert job["sections"]["intersections"]["create"] == 1
    assert job["sections"]["devices"]["create"] == 2
    # 设备引用本批次新建的路口会给出提示级 warning，不影响提交
    assert job["warning_rows"] == 2
    assert {item["severity"] for item in job["errors"]} == {"WARNING"}

    committed = api.post(f"{API}/imports/{job['id']}/commit")
    assert committed.status_code == 200
    result = committed.json()
    assert result["status"] == "COMMITTED"
    assert "导入完成" in result["message"]

    intersection = db_session.scalar(select(Intersection).where(Intersection.code == code))
    assert intersection is not None
    assert intersection.region_id == region.id
    assert float(intersection.longitude) == pytest.approx(117.200123)

    devices = db_session.scalars(select(Device).where(Device.intersection_id == intersection.id)).all()
    assert {device.device_code for device in devices} == {"SIGNAL-01", "SIGNAL-02"}
    mac = db_session.scalar(select(Device.mac_address).where(Device.device_code == "SIGNAL-01"))
    assert mac == "AA:BB:CC:DD:EE:01"

    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.business_type == "import_job",
            AuditLog.business_id == job["job_no"],
            AuditLog.operation_type == "IMPORT",
        )
    )
    assert audit is not None
    assert audit.operator_name == "local-dev"

    again = api.post(f"{API}/imports/{job['id']}/commit")
    assert again.status_code == 409


def test_validation_errors_and_report(api: TestClient, db_session: Session) -> None:
    code = f"B5-{_suffix()}"
    content = _workbook(
        [
            _intersection_row(code, "重复路口", "NO-REGION", status="BAD"),
            _intersection_row(code, "重复路口 2"),
        ],
        [
            _device_row("UNKNOWN-ROAD", "DEV-01", "未知路口设备"),
            _device_row(code, "DEV-02", "非法 MAC 设备", "NOPE_TYPE", mac="ZZ:ZZ"),
        ],
    )

    response = _upload(api, content)
    assert response.status_code == 201
    job = response.json()
    assert job["status"] == "FAILED"
    assert job["can_commit"] is False
    assert job["error_rows"] == 4
    assert job["error_total"] > 0
    codes = {item["error_code"] for item in job["errors"]}
    assert {"UNKNOWN_REGION", "INVALID_STATUS", "DUPLICATE_IN_FILE", "UNKNOWN_INTERSECTION"} <= codes
    assert {"UNKNOWN_DEVICE_TYPE", "INVALID_MAC"} <= codes

    blocked = api.post(f"{API}/imports/{job['id']}/commit")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "CONFLICT"

    report = api.get(f"{API}/imports/{job['id']}/error-report")
    assert report.status_code == 200
    assert report.headers["content-type"].startswith("text/csv")
    text = report.content.decode("utf-8")
    assert text.startswith("\ufeff")
    assert "UNKNOWN_REGION" in text
    assert "错误说明" in text

    errors_page = api.get(f"{API}/imports/{job['id']}/errors", params={"page": 1, "page_size": 2})
    assert errors_page.status_code == 200
    page = errors_page.json()
    assert page["total"] == job["error_total"]
    assert len(page["items"]) == 2
    assert page["pages"] >= 2


def test_update_mode(api: TestClient, db_session: Session) -> None:
    intersection = make_intersection(db_session, code=f"B5-{_suffix()}", name="旧路口名称")
    device_type = make_device_type(db_session, "SIGNAL")
    device = make_device(db_session, intersection, device_type, code="SIGNAL-01")

    content = _workbook(
        [_intersection_row(intersection.code, "新路口名称", status="ACTIVE", description="更新说明")],
        [
            _device_row(
                intersection.code,
                device.device_code,
                "新设备名称",
                "SIGNAL",
                "宇视",
                "M-2",
                "SN-2",
                status="ONLINE",
            )
        ],
    )

    uploaded = _upload(api, content, mode="UPDATE")
    assert uploaded.status_code == 201
    job = uploaded.json()
    assert job["status"] == "READY"
    assert job["sections"]["intersections"]["update"] == 1
    assert job["sections"]["devices"]["update"] == 1

    committed = api.post(f"{API}/imports/{job['id']}/commit")
    assert committed.status_code == 200
    assert committed.json()["status"] == "COMMITTED"

    db_session.refresh(intersection)
    db_session.refresh(device)
    assert intersection.name == "新路口名称"
    assert intersection.status == "ACTIVE"
    assert device.device_name == "新设备名称"
    assert device.status == "ONLINE"
    assert device.manufacturer == "宇视"


def test_update_mode_missing_row(api: TestClient, db_session: Session) -> None:
    content = _workbook([_intersection_row(f"B5-{_suffix()}", "不存在的路口")], [])

    response = _upload(api, content, mode="UPDATE")
    assert response.status_code == 201
    job = response.json()
    assert job["status"] == "FAILED"
    assert "INTERSECTION_NOT_FOUND" in {item["error_code"] for item in job["errors"]}


def test_incremental_mode(api: TestClient, db_session: Session) -> None:
    existing = make_intersection(db_session, code=f"B5-{_suffix()}", name="增量旧名称")
    device_type = make_device_type(db_session, "SIGNAL")
    existing_device = make_device(db_session, existing, device_type, code="SIGNAL-01")
    new_code = f"B5-{_suffix()}"
    content = _workbook(
        [
            _intersection_row(existing.code, "增量新名称", status="SUSPENDED"),
            _intersection_row(new_code, "增量新建路口", status="PLANNING"),
        ],
        [
            _device_row(existing.code, existing_device.device_code, "增量更新设备", status="OFFLINE"),
            _device_row(new_code, "SIGNAL-02", "增量新建设备", status="PLANNED"),
        ],
    )

    uploaded = _upload(api, content, mode="INCREMENTAL")
    assert uploaded.status_code == 201
    job = uploaded.json()
    assert job["status"] == "READY"
    assert job["sections"]["intersections"] == {
        "sheet": INTERSECTION_SHEET,
        "rows": 2,
        "valid": 2,
        "create": 1,
        "update": 1,
        "errors": 0,
        "warnings": 0,
    }

    committed = api.post(f"{API}/imports/{job['id']}/commit")
    assert committed.status_code == 200
    assert committed.json()["status"] == "COMMITTED"

    db_session.refresh(existing)
    db_session.refresh(existing_device)
    assert existing.name == "增量新名称"
    assert existing.status == "SUSPENDED"
    assert existing_device.device_name == "增量更新设备"
    assert existing_device.status == "OFFLINE"
    created = db_session.scalar(select(Intersection).where(Intersection.code == new_code))
    assert created is not None
    created_devices = db_session.scalars(select(Device).where(Device.intersection_id == created.id)).all()
    assert [device.device_code for device in created_devices] == ["SIGNAL-02"]


def test_commit_rollback_on_stale_reference(api: TestClient, db_session: Session) -> None:
    region = _region(db_session)
    code = f"B5-{_suffix()}"
    content = _workbook([_intersection_row(code, "回滚验证路口", region.code)], [])

    uploaded = _upload(api, content)
    assert uploaded.status_code == 201
    job = uploaded.json()
    assert job["status"] == "READY"

    # 校验后区域被删除，提交时引用失效，任务应整体回滚
    db_session.delete(region)
    db_session.flush()

    committed = api.post(f"{API}/imports/{job['id']}/commit")
    assert committed.status_code == 200
    result = committed.json()
    assert result["status"] == "ROLLED_BACK"
    assert "回滚" in result["message"]
    assert db_session.scalar(select(Intersection).where(Intersection.code == code)) is None

    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.business_type == "import_job",
            AuditLog.business_id == job["job_no"],
            AuditLog.operation_type == "IMPORT",
        )
    )
    assert audit is not None
    assert audit.new_value["status"] == "ROLLED_BACK"


def test_role_guard_and_file_type(viewer_api: TestClient) -> None:
    assert viewer_api.get(f"{API}/imports/template").status_code == 200
    assert viewer_api.get(f"{API}/imports").status_code == 200

    content = _workbook([_intersection_row(f"B5-{_suffix()}", "只读用户路口")], [])
    blocked = _upload(viewer_api, content)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "FORBIDDEN"

    bad_type = viewer_api.post(
        f"{API}/imports",
        files={"file": ("import.txt", b"not excel", "text/plain")},
        data={"mode": "CREATE"},
    )
    assert bad_type.status_code in {403, 422}


def test_create_mode_conflict(api: TestClient, db_session: Session) -> None:
    existing = make_intersection(db_session, code=f"B5-{_suffix()}", name="已存在路口")
    content = _workbook([_intersection_row(existing.code, "重复创建")], [])

    uploaded = _upload(api, content)
    assert uploaded.status_code == 201
    job = uploaded.json()
    assert job["status"] == "FAILED"
    assert "INTERSECTION_EXISTS" in {item["error_code"] for item in job["errors"]}


def test_reject_non_xlsx(api: TestClient) -> None:
    response = _upload(api, b"plain text", name="import.csv")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
