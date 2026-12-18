"""变更审批服务：申请、审批、实施与取消的完整状态机。

安全约定：
- 申请人不得审批自己的变更单，保证双人复核；
- 仅 APPROVED 状态允许实施，实施时复用设备 IP 绑定、Sub 扩容等既有服务；
- 每次状态流转与业务变更在同一事务内提交，并写入 change_request 审计。
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.security import SUPER_ADMIN, UserContext
from app.models import ChangeRequest, Device, Intersection, IntersectionNetwork, Subnet
from app.schemas.pagination import Page, PageParams
from app.services.catalog.common import iso, like
from app.services.ipam.assignments import bind_device_ip
from app.services.ipam.audit import record as record_audit
from app.services.ipam.supplement import create_supplement, plan_supplement

REQUEST_TYPES = ("IP_CHANGE", "SUB_EXPANSION", "VLAN_ADJUST", "DEVICE_OFFLINE")
# 这两类变更缺少可自动执行的业务服务，实施时要求回填说明并仅登记
NOTE_REQUIRED_TYPES = ("VLAN_ADJUST", "DEVICE_OFFLINE")
CANCELLABLE_STATUSES = ("DRAFT", "PENDING")


def _now() -> datetime:
    return datetime.now(UTC)


def change_payload(cr: ChangeRequest) -> dict[str, Any]:
    """变更单对外结构，列表与详情共用。"""
    return {
        "id": str(cr.id),
        "request_no": cr.request_no,
        "request_type": cr.request_type,
        "target_type": cr.target_type,
        "target_id": cr.target_id,
        "before_value": cr.before_value,
        "after_value": cr.after_value,
        "status": cr.status,
        "reason": cr.reason,
        "applicant": (
            None if cr.applicant_id is None else {"id": cr.applicant_id, "name": cr.applicant_name}
        ),
        "reviewer": None if cr.reviewer_id is None else {"id": cr.reviewer_id, "name": cr.reviewer_name},
        "reviewed_at": iso(cr.reviewed_at),
        "review_comment": cr.review_comment,
        "implemented_at": iso(cr.implemented_at),
        "implementation_note": cr.implementation_note,
        "created_at": iso(cr.created_at),
        "updated_at": iso(cr.updated_at),
    }


def _snapshot(cr: ChangeRequest) -> dict[str, Any]:
    return {
        "request_no": cr.request_no,
        "request_type": cr.request_type,
        "target_type": cr.target_type,
        "target_id": cr.target_id,
        "status": cr.status,
        "reason": cr.reason,
        "after_value": cr.after_value,
    }


def _next_request_no(db: Session, moment: datetime) -> str:
    """按天递增生成单号 CHG-YYYYMMDD-XXXX；唯一约束兜底并发冲突。"""
    prefix = f"CHG-{moment:%Y%m%d}-"
    latest = db.scalar(
        select(func.max(ChangeRequest.request_no)).where(ChangeRequest.request_no.like(f"{prefix}%"))
    )
    sequence = int(latest[-4:]) + 1 if latest else 1
    return f"{prefix}{sequence:04d}"


def _get(db: Session, request_id: uuid.UUID, *, lock: bool = False) -> ChangeRequest:
    statement = select(ChangeRequest).where(ChangeRequest.id == request_id)
    if lock:
        statement = statement.with_for_update()
    cr = db.scalar(statement)
    if cr is None:
        raise NotFoundError("变更单不存在", details={"change_request_id": str(request_id)})
    return cr


def _require_status(cr: ChangeRequest, allowed: tuple[str, ...], action: str) -> None:
    if cr.status not in allowed:
        raise ConflictError(
            f"变更单当前状态为 {cr.status}，不允许{action}",
            details={
                "change_request_id": str(cr.id),
                "status": cr.status,
                "allowed_statuses": list(allowed),
            },
        )


def _require_applicant(cr: ChangeRequest, user: UserContext) -> None:
    if cr.applicant_id != user.subject and SUPER_ADMIN not in user.roles:
        raise ForbiddenError(
            "只有申请人本人可以执行该操作",
            details={"change_request_id": str(cr.id), "applicant_id": cr.applicant_id},
        )


def _require_keys(value: Any, label: str, keys: tuple[str, ...]) -> dict[str, Any]:
    missing = [key for key in keys if not (isinstance(value, dict) and value.get(key) not in (None, ""))]
    if missing:
        raise ValidationAppError(f"{label}缺少必要字段：{', '.join(missing)}", details={"missing": missing})
    return value


def _validate_payload(request_type: str, target_id: str | None, after_value: Any) -> None:
    """按变更类型校验实施所需字段，避免审批通过后才发现无法执行。"""
    if request_type == "IP_CHANGE":
        _require_keys(after_value, "IP 变更", ("device_id", "subnet_id", "ip_address"))
    elif request_type == "SUB_EXPANSION":
        values = _require_keys(after_value, "Sub 扩容", ("subnet_id", "device_count"))
        count = values.get("device_count")
        if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
            raise ValidationAppError("Sub 扩容的 device_count 必须为正整数", details={"device_count": count})
    elif not target_id:
        raise ValidationAppError(
            f"{request_type} 变更需填写目标对象 ID", details={"request_type": request_type}
        )


def _as_uuid(value: Any, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError) as exc:
        raise ValidationAppError(f"变更单中的 {field} 不是合法的 UUID", details={field: str(value)}) from exc


def create_change_request(
    db: Session,
    *,
    request_type: str,
    target_type: str,
    target_id: str,
    before_value: dict[str, Any] | None,
    after_value: dict[str, Any] | None,
    reason: str,
    applicant: UserContext,
) -> dict[str, Any]:
    """创建草稿：不触碰业务数据，提交审批后才进入复核流程。"""
    _validate_payload(request_type, target_id, after_value)
    moment = _now()
    cr = ChangeRequest(
        request_no=_next_request_no(db, moment),
        request_type=request_type,
        target_type=target_type,
        target_id=target_id,
        before_value=before_value,
        after_value=after_value,
        status="DRAFT",
        reason=reason,
        applicant_id=applicant.subject,
        applicant_name=applicant.username,
    )
    db.add(cr)
    db.flush()
    record_audit(
        db,
        operator=applicant.username,
        operation_type="CREATE",
        business_type="change_request",
        business_id=str(cr.id),
        new_value=_snapshot(cr),
        reason=reason,
    )
    return change_payload(cr)


def update_change_request(
    db: Session,
    request_id: uuid.UUID,
    *,
    changes: dict[str, Any],
    operator: UserContext,
) -> dict[str, Any]:
    """编辑草稿：仅申请人本人可改，提交后锁定。"""
    cr = _get(db, request_id, lock=True)
    _require_status(cr, ("DRAFT",), "编辑")
    _require_applicant(cr, operator)
    before = _snapshot(cr)
    for field in ("target_type", "target_id", "before_value", "after_value", "reason"):
        if field in changes and changes[field] is not None:
            setattr(cr, field, changes[field])
    _validate_payload(cr.request_type, cr.target_id, cr.after_value)
    db.flush()
    record_audit(
        db,
        operator=operator.username,
        operation_type="UPDATE",
        business_type="change_request",
        business_id=str(cr.id),
        old_value=before,
        new_value=_snapshot(cr),
        reason="编辑变更草稿",
    )
    return change_payload(cr)


def submit_change_request(db: Session, request_id: uuid.UUID, *, operator: UserContext) -> dict[str, Any]:
    """提交审批：DRAFT → PENDING。"""
    cr = _get(db, request_id, lock=True)
    _require_status(cr, ("DRAFT",), "提交审批")
    _require_applicant(cr, operator)
    _validate_payload(cr.request_type, cr.target_id, cr.after_value)
    previous = cr.status
    cr.status = "PENDING"
    db.flush()
    record_audit(
        db,
        operator=operator.username,
        operation_type="UPDATE",
        business_type="change_request",
        business_id=str(cr.id),
        old_value={"status": previous},
        new_value={"status": cr.status},
        reason="提交变更审批",
    )
    return change_payload(cr)


def review_change_request(
    db: Session,
    request_id: uuid.UUID,
    *,
    approve: bool,
    comment: str | None,
    reviewer: UserContext,
) -> dict[str, Any]:
    """审批：PENDING → APPROVED/REJECTED，申请人不能自审。"""
    cr = _get(db, request_id, lock=True)
    _require_status(cr, ("PENDING",), "审批")
    if cr.applicant_id is not None and cr.applicant_id == reviewer.subject:
        raise ConflictError(
            "申请人不能审批自己提交的变更单，需由其他审批人复核",
            details={"change_request_id": str(cr.id), "applicant_id": cr.applicant_id},
        )
    previous = cr.status
    cr.status = "APPROVED" if approve else "REJECTED"
    cr.reviewer_id = reviewer.subject
    cr.reviewer_name = reviewer.username
    cr.reviewed_at = _now()
    cr.review_comment = comment
    db.flush()
    record_audit(
        db,
        operator=reviewer.username,
        operation_type="APPROVE",
        business_type="change_request",
        business_id=str(cr.id),
        old_value={"status": previous},
        new_value={"status": cr.status, "reviewer": reviewer.username, "comment": comment},
        reason=comment or ("审批通过" if approve else "审批驳回"),
    )
    return change_payload(cr)


def cancel_change_request(
    db: Session, request_id: uuid.UUID, *, reason: str, operator: UserContext
) -> dict[str, Any]:
    """撤销：DRAFT/PENDING → CANCELLED，仅申请人本人或超级管理员可操作。"""
    cr = _get(db, request_id, lock=True)
    _require_status(cr, CANCELLABLE_STATUSES, "取消")
    _require_applicant(cr, operator)
    previous = cr.status
    cr.status = "CANCELLED"
    # 模型没有独立的撤销原因列，写入审批意见列（该状态下审批意见必为空）
    cr.review_comment = f"撤销原因：{reason}"
    db.flush()
    record_audit(
        db,
        operator=operator.username,
        operation_type="UPDATE",
        business_type="change_request",
        business_id=str(cr.id),
        old_value={"status": previous},
        new_value={"status": cr.status, "cancel_reason": reason},
        reason=reason,
    )
    return change_payload(cr)


def implement_change_request(
    db: Session, request_id: uuid.UUID, *, note: str | None, operator: UserContext
) -> dict[str, Any]:
    """实施：APPROVED → IMPLEMENTED，按变更类型复用既有业务服务。"""
    cr = _get(db, request_id, lock=True)
    _require_status(cr, ("APPROVED",), "实施")
    if cr.request_type in NOTE_REQUIRED_TYPES and not (note and note.strip()):
        raise ValidationAppError(
            f"{cr.request_type} 变更需填写实施说明，记录线下执行结果",
            details={"request_type": cr.request_type},
        )
    result = _apply_change(db, cr, operator=operator, note=note)
    previous = cr.status
    cr.status = "IMPLEMENTED"
    cr.implemented_at = _now()
    cr.implementation_note = note or "实施完成"
    db.flush()
    record_audit(
        db,
        operator=operator.username,
        operation_type="UPDATE",
        business_type="change_request",
        business_id=str(cr.id),
        old_value={"status": previous},
        new_value={"status": cr.status, **result},
        reason=f"变更单 {cr.request_no} 实施完成",
    )
    return change_payload(cr)


def _apply_change(
    db: Session, cr: ChangeRequest, *, operator: UserContext, note: str | None
) -> dict[str, Any]:
    """按类型执行变更；IP 变更与 Sub 扩容直接复用既有服务并保留原审计链路。"""
    values = cr.after_value or {}
    if cr.request_type == "IP_CHANGE":
        device_id = _as_uuid(values.get("device_id"), "device_id")
        subnet_id = _as_uuid(values.get("subnet_id"), "subnet_id")
        ip_address = str(values.get("ip_address") or "")
        result = bind_device_ip(
            db,
            device_id,
            subnet_id=subnet_id,
            ip_address=ip_address,
            reason=f"变更单 {cr.request_no} 实施",
            operator=operator.username,
        )
        binding = result.get("binding") or {}
        return {
            "implementation": "IP_CHANGE",
            "device_id": str(device_id),
            "ip_address": binding.get("ip_address") or ip_address,
            "released_bindings": len(result.get("released") or []),
        }
    if cr.request_type == "SUB_EXPANSION":
        anchor_id = _as_uuid(values.get("subnet_id"), "subnet_id")
        device_count = int(values.get("device_count") or 0)
        subnet = db.get(Subnet, anchor_id)
        if subnet is None:
            raise NotFoundError("变更单关联的地址段不存在", details={"subnet_id": str(anchor_id)})
        if subnet.status == "DISABLED":
            raise ConflictError(
                "停用的地址段不能扩容", details={"subnet_id": str(subnet.id), "status": subnet.status}
            )
        network = db.get(IntersectionNetwork, subnet.network_id)
        if network is None:
            raise ConflictError("地址段所属路口网络不存在", details={"subnet_id": str(subnet.id)})
        intersection = db.get(Intersection, network.intersection_id)
        if intersection is None:
            raise ConflictError("地址段所属路口不存在", details={"network_id": str(network.id)})
        plan = plan_supplement(
            db,
            network=network,
            anchor=subnet,
            intersection_code=intersection.code,
            device_count=device_count,
            growth_rate=values.get("growth_rate"),
        )
        created = create_supplement(
            db, network=network, plan=plan, reason=cr.reason, created_by=operator.username
        )
        record_audit(
            db,
            operator=operator.username,
            operation_type="EXPAND",
            business_type="subnet",
            business_id=str(created.id),
            new_value={
                "network_id": str(network.id),
                "subnet_code": created.subnet_code,
                "cidr": created.cidr,
                "gateway_ip": created.gateway_ip,
                "vlan_id": plan.vlan_number,
                "device_count": device_count,
                "remaining_capacity": plan.remaining_capacity,
                "change_request_no": cr.request_no,
            },
            reason=f"变更单 {cr.request_no} 实施",
        )
        return {
            "implementation": "SUB_EXPANSION",
            "subnet_id": str(created.id),
            "subnet_code": created.subnet_code,
            "status": created.status,
        }
    if cr.request_type == "DEVICE_OFFLINE":
        device = _target_device(db, cr)
        previous = device.status
        if previous != "RETIRED":
            device.status = "OFFLINE"
            db.flush()
            record_audit(
                db,
                operator=operator.username,
                operation_type="UPDATE",
                business_type="device",
                business_id=str(device.id),
                old_value={"status": previous},
                new_value={"status": device.status},
                reason=f"变更单 {cr.request_no} 实施",
            )
        return {
            "implementation": "DEVICE_OFFLINE",
            "device_id": str(device.id),
            "previous_status": previous,
            "status": device.status,
        }
    # VLAN 调整依赖线下网络配置，这里只登记实施说明
    return {"implementation": "VLAN_ADJUST", "note": note}


def _target_device(db: Session, cr: ChangeRequest) -> Device:
    values = cr.after_value or {}
    device_id = _as_uuid(values.get("device_id") or cr.target_id, "device_id")
    device = db.get(Device, device_id)
    if device is None:
        raise NotFoundError("变更单关联的设备不存在", details={"device_id": str(device_id)})
    return device


def list_change_requests(
    db: Session,
    *,
    params: PageParams,
    viewer: UserContext,
    scope: str = "ALL",
    status: str | None = None,
    request_type: str | None = None,
    applicant: str | None = None,
) -> Page:
    """列表查询：scope 区分我的申请、待我审批与全部单据。"""
    filters = []
    if scope == "MINE":
        filters.append(ChangeRequest.applicant_id == viewer.subject)
    elif scope == "PENDING_APPROVAL":
        filters.append(ChangeRequest.status == "PENDING")
        filters.append(
            or_(ChangeRequest.applicant_id.is_(None), ChangeRequest.applicant_id != viewer.subject)
        )
    if status:
        filters.append(ChangeRequest.status == status)
    if request_type:
        filters.append(ChangeRequest.request_type == request_type)
    if applicant:
        filters.append(
            or_(
                ChangeRequest.applicant_name.ilike(like(applicant)),
                ChangeRequest.applicant_id.ilike(like(applicant)),
            )
        )

    total = db.scalar(select(func.count(ChangeRequest.id)).where(*filters)) or 0
    rows = db.scalars(
        select(ChangeRequest)
        .where(*filters)
        .order_by(ChangeRequest.created_at.desc(), ChangeRequest.request_no.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[change_payload(row) for row in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def get_change_request(db: Session, request_id: uuid.UUID) -> dict[str, Any]:
    return change_payload(_get(db, request_id))
