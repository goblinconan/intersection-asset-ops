"""变更审批接口测试：状态机、双人复核、实施复用与审计落库。"""

import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import AuditLog, DeviceIp, Subnet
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
REQUEST_NO_PATTERN = re.compile(r"^CHG-\d{8}-\d{4}$")

PLANNER = ("planner", {"PLANNER"})
APPROVER = ("approver", {"APPROVER"})
OPS = ("ops", {"OPS"})
VIEWER = ("viewer", {"VIEWER"})
ADMIN = ("admin", {"SUPER_ADMIN"})


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _pool_cidr() -> str:
    token = uuid.uuid4().int
    return f"10.{100 + token % 100}.{token // 100 % 200}.0/24"


@pytest.fixture
def call(db_session: Session):
    """按角色发起请求：每次调用重置登录用户覆盖，避免多角色互相污染。"""

    def _call(user: tuple[str, set[str]], method: str, path: str, **kwargs):
        username, roles = user
        context = UserContext(
            subject=f"test-{username}",
            username=username,
            display_name=f"{username} 用户",
            email=None,
            roles=frozenset(roles),
            expires_at=0,
        )
        app.dependency_overrides[get_db] = lambda: db_session
        app.dependency_overrides[get_current_user] = lambda: context
        with TestClient(app) as client:
            return getattr(client, method)(f"{API}{path}", **kwargs)

    try:
        yield _call
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def scene(db_session: Session):
    """同一路口下的 ACTIVE 地址段与设备，供 IP 变更与扩容用例复用。"""
    domain = make_domain(db_session, code=f"B8-{_suffix()}")
    pool_cidr = _pool_cidr()
    pool = make_pool(db_session, domain, cidr=pool_cidr, code=f"B8-P-{_suffix()}")
    intersection = make_intersection(db_session, f"TJ-B8-{_suffix()}", "B8 测试路口")
    network = make_network(db_session, intersection, domain)
    subnet = make_subnet(
        db_session,
        network,
        pool,
        cidr=f"{pool_cidr.rsplit('.', 1)[0]}.0/28",
        status="ACTIVE",
    )
    device = make_device(db_session, intersection, make_device_type(db_session), code=f"DEV-B8-{_suffix()}")
    return {"intersection": intersection, "subnet": subnet, "device": device, "network": network}


def _create(call, user, *, request_type="SUB_EXPANSION", **overrides):
    payload = {
        "request_type": request_type,
        "target_type": "SUBNET",
        "target_id": overrides.pop("target_id", str(uuid.uuid4())),
        "before_value": {"remaining_capacity": 10},
        "after_value": overrides.pop("after_value", None),
        "reason": overrides.pop("reason", "容量不足，需新增补充地址段"),
    }
    if payload["after_value"] is None:
        payload["after_value"] = {"subnet_id": payload["target_id"], "device_count": 50}
    payload.update(overrides)
    return call(user, "post", "/change-requests", json=payload)


def _approved(call, user, *, request_type="SUB_EXPANSION", approver=APPROVER, **overrides):
    created = _create(call, user, request_type=request_type, **overrides)
    assert created.status_code == 200, created.text
    request_id = created.json()["id"]
    assert call(user, "post", f"/change-requests/{request_id}/submit").status_code == 200
    approved = call(approver, "post", f"/change-requests/{request_id}/approve", json={})
    assert approved.status_code == 200, approved.text
    return request_id


def test_create_draft_and_list_mine(call, scene) -> None:
    created = _create(call, PLANNER, target_id=str(scene["subnet"].id))

    assert created.status_code == 200, created.text
    data = created.json()
    assert data["status"] == "DRAFT"
    assert REQUEST_NO_PATTERN.match(data["request_no"])
    assert data["applicant"]["name"] == "planner"
    assert data["reviewer"] is None

    listed = call(PLANNER, "get", "/change-requests", params={"scope": "MINE"})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["request_no"] == data["request_no"]

    filtered = call(
        PLANNER,
        "get",
        "/change-requests",
        params={"scope": "MINE", "status": "PENDING"},
    )
    assert filtered.json()["total"] == 0


def test_submit_approve_flow_and_audit(call, db_session: Session, scene) -> None:
    created = _create(call, PLANNER, target_id=str(scene["subnet"].id))
    request_id = created.json()["id"]

    submitted = call(PLANNER, "post", f"/change-requests/{request_id}/submit")
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "PENDING"

    approved = call(
        APPROVER,
        "post",
        f"/change-requests/{request_id}/approve",
        json={"comment": "容量评估通过"},
    )
    assert approved.status_code == 200, approved.text
    data = approved.json()
    assert data["status"] == "APPROVED"
    assert data["reviewer"]["name"] == "approver"
    assert data["review_comment"] == "容量评估通过"

    logs = db_session.scalars(
        select(AuditLog)
        .where(AuditLog.business_type == "change_request", AuditLog.business_id == request_id)
        .order_by(AuditLog.id)
    ).all()
    assert [log.operation_type for log in logs] == ["CREATE", "UPDATE", "APPROVE"]
    assert logs[-1].old_value == {"status": "PENDING"}
    assert logs[-1].new_value["status"] == "APPROVED"


def test_self_approval_forbidden(call, scene) -> None:
    created = _create(call, ADMIN, target_id=str(scene["subnet"].id))
    request_id = created.json()["id"]
    assert call(ADMIN, "post", f"/change-requests/{request_id}/submit").status_code == 200

    response = call(ADMIN, "post", f"/change-requests/{request_id}/approve", json={})

    assert response.status_code == 409
    assert "申请人不能审批" in response.json()["error"]["message"]


def test_approve_requires_pending_and_no_double_review(call, scene) -> None:
    created = _create(call, PLANNER, target_id=str(scene["subnet"].id))
    request_id = created.json()["id"]

    early = call(APPROVER, "post", f"/change-requests/{request_id}/approve", json={})
    assert early.status_code == 409

    assert call(PLANNER, "post", f"/change-requests/{request_id}/submit").status_code == 200
    assert call(APPROVER, "post", f"/change-requests/{request_id}/approve", json={}).status_code == 200
    twice = call(APPROVER, "post", f"/change-requests/{request_id}/approve", json={})
    assert twice.status_code == 409


def test_reject_requires_comment_and_blocks_implement(call, scene) -> None:
    created = _create(call, PLANNER, target_id=str(scene["subnet"].id))
    request_id = created.json()["id"]
    assert call(PLANNER, "post", f"/change-requests/{request_id}/submit").status_code == 200

    empty = call(APPROVER, "post", f"/change-requests/{request_id}/reject", json={})
    assert empty.status_code == 422

    rejected = call(
        APPROVER,
        "post",
        f"/change-requests/{request_id}/reject",
        json={"comment": "扩容依据不足"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["review_comment"] == "扩容依据不足"

    blocked = call(OPS, "post", f"/change-requests/{request_id}/implement", json={})
    assert blocked.status_code == 409


def test_implement_requires_approved_and_ops_role(call, scene) -> None:
    created = _create(call, PLANNER, target_id=str(scene["subnet"].id))
    request_id = created.json()["id"]

    draft = call(OPS, "post", f"/change-requests/{request_id}/implement", json={})
    assert draft.status_code == 409

    assert call(PLANNER, "post", f"/change-requests/{request_id}/submit").status_code == 200
    assert call(APPROVER, "post", f"/change-requests/{request_id}/approve", json={}).status_code == 200

    forbidden = call(APPROVER, "post", f"/change-requests/{request_id}/implement", json={})
    assert forbidden.status_code == 403


def test_implement_ip_change_binds_device(call, db_session: Session, scene) -> None:
    subnet: Subnet = scene["subnet"]
    device = scene["device"]
    ip = f"{str(subnet.network_address).rsplit('.', 1)[0]}.2"
    after_value = {"device_id": str(device.id), "subnet_id": str(subnet.id), "ip_address": ip}
    request_id = _approved(
        call,
        PLANNER,
        request_type="IP_CHANGE",
        target_type="DEVICE",
        target_id=str(device.id),
        after_value=after_value,
    )

    implemented = call(
        OPS, "post", f"/change-requests/{request_id}/implement", json={"note": "设备已在新地址上线"}
    )

    assert implemented.status_code == 200, implemented.text
    assert implemented.json()["status"] == "IMPLEMENTED"
    binding = db_session.scalar(
        select(DeviceIp).where(DeviceIp.device_id == device.id, DeviceIp.binding_status == "ACTIVE")
    )
    assert binding is not None
    assert str(binding.ip_address) == ip


def test_implement_sub_expansion_creates_subnet(call, db_session: Session, scene) -> None:
    request_id = _approved(call, PLANNER, target_id=str(scene["subnet"].id))

    implemented = call(OPS, "post", f"/change-requests/{request_id}/implement", json={"note": "已分配新网段"})

    assert implemented.status_code == 200, implemented.text
    assert implemented.json()["status"] == "IMPLEMENTED"
    created = db_session.scalar(
        select(Subnet).where(Subnet.network_id == scene["network"].id, Subnet.subnet_type == "SUB")
    )
    assert created is not None
    assert created.status == "PENDING_NETWORK"
    expand_log = db_session.scalar(
        select(AuditLog).where(
            AuditLog.business_type == "subnet",
            AuditLog.business_id == str(created.id),
            AuditLog.operation_type == "EXPAND",
        )
    )
    assert expand_log is not None


def test_implement_device_offline_requires_note(call, db_session: Session, scene) -> None:
    device = scene["device"]
    request_id = _approved(
        call,
        OPS,
        request_type="DEVICE_OFFLINE",
        target_type="DEVICE",
        target_id=str(device.id),
        after_value={"device_id": str(device.id)},
    )

    missing_note = call(OPS, "post", f"/change-requests/{request_id}/implement", json={})
    assert missing_note.status_code == 422

    implemented = call(
        OPS, "post", f"/change-requests/{request_id}/implement", json={"note": "设备已断电下架"}
    )
    assert implemented.status_code == 200, implemented.text
    db_session.refresh(device)
    assert device.status == "OFFLINE"


def test_cancel_draft_and_repeat_cancel_conflict(call, scene) -> None:
    created = _create(call, PLANNER, target_id=str(scene["subnet"].id))
    request_id = created.json()["id"]

    cancelled = call(
        PLANNER,
        "post",
        f"/change-requests/{request_id}/cancel",
        json={"reason": "需求取消"},
    )
    assert cancelled.status_code == 200
    data = cancelled.json()
    assert data["status"] == "CANCELLED"
    assert data["cancel_reason"] == "需求取消"
    assert data["review_comment"] is None

    again = call(PLANNER, "post", f"/change-requests/{request_id}/cancel", json={"reason": "重复取消"})
    assert again.status_code == 409


def test_edit_only_applicant_and_only_draft(call, scene) -> None:
    created = _create(call, PLANNER, target_id=str(scene["subnet"].id))
    request_id = created.json()["id"]

    other = call(OPS, "patch", f"/change-requests/{request_id}", json={"reason": "运维修改"})
    assert other.status_code == 403

    edited = call(PLANNER, "patch", f"/change-requests/{request_id}", json={"reason": "补充扩容依据"})
    assert edited.status_code == 200
    assert edited.json()["reason"] == "补充扩容依据"

    assert call(PLANNER, "post", f"/change-requests/{request_id}/submit").status_code == 200
    locked = call(PLANNER, "patch", f"/change-requests/{request_id}", json={"reason": "提交后再改"})
    assert locked.status_code == 409


def test_role_guards_for_create_and_pending_scope(call, scene) -> None:
    assert _create(call, VIEWER, target_id=str(scene["subnet"].id)).status_code == 403
    assert _create(call, APPROVER, target_id=str(scene["subnet"].id)).status_code == 403

    created = _create(call, PLANNER, target_id=str(scene["subnet"].id))
    request_id = created.json()["id"]
    assert call(PLANNER, "post", f"/change-requests/{request_id}/submit").status_code == 200

    planner_view = call(PLANNER, "get", "/change-requests", params={"scope": "PENDING_APPROVAL"})
    assert planner_view.status_code == 403

    approver_view = call(APPROVER, "get", "/change-requests", params={"scope": "PENDING_APPROVAL"})
    assert approver_view.status_code == 200
    assert approver_view.json()["total"] == 1


def test_create_ip_change_requires_implementation_fields(call) -> None:
    response = call(
        PLANNER,
        "post",
        "/change-requests",
        json={
            "request_type": "IP_CHANGE",
            "target_type": "DEVICE",
            "target_id": str(uuid.uuid4()),
            "after_value": {"ip_address": "10.0.0.2"},
            "reason": "设备换址",
        },
    )

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert set(body["details"]["missing"]) == {"device_id", "subnet_id"}


def test_detail_returns_before_and_after_values(call, scene) -> None:
    before = {"ip_address": "10.0.0.2", "status": "ONLINE"}
    after = {"ip_address": "10.0.0.3", "status": "ONLINE"}
    created = _create(
        call,
        PLANNER,
        request_type="VLAN_ADJUST",
        target_type="NETWORK",
        target_id=str(scene["network"].id),
        before_value=before,
        after_value=after,
        reason="VLAN 规划调整",
    )
    assert created.status_code == 200, created.text

    detail = call(PLANNER, "get", f"/change-requests/{created.json()['id']}")

    assert detail.status_code == 200
    assert detail.json()["before_value"] == before
    assert detail.json()["after_value"] == after
    assert detail.json()["request_type"] == "VLAN_ADJUST"
