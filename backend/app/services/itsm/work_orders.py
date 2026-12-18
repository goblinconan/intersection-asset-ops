"""工单服务：建档、指派、状态流转与统计。"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    WORK_ORDER_TRANSITIONS,
    Asset,
    Incident,
    MonitorAlert,
    WorkOrder,
)
from app.schemas.itsm import WorkOrderCreate, WorkOrderTransition, WorkOrderUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _incident_payload(incident: Incident) -> dict[str, Any]:
    return {
        "id": str(incident.id),
        "alert_id": str(incident.alert_id) if incident.alert_id else None,
        "work_order_id": str(incident.work_order_id) if incident.work_order_id else None,
        "title": incident.title,
        "root_cause": incident.root_cause,
        "impact": incident.impact,
        "status": incident.status,
        "created_at": iso(incident.created_at),
    }


def _payload(
    work_order: WorkOrder,
    *,
    asset: Asset | None = None,
    alert_title: str | None = None,
) -> dict[str, Any]:
    return {
        "id": str(work_order.id),
        "code": work_order.code,
        "asset_id": str(work_order.asset_id) if work_order.asset_id else None,
        "asset_no": asset.asset_no if asset else None,
        "asset_name": asset.name if asset else None,
        "alert_id": str(work_order.alert_id) if work_order.alert_id else None,
        "alert_title": alert_title,
        "work_order_type": work_order.work_order_type,
        "title": work_order.title,
        "description": work_order.description,
        "priority": work_order.priority,
        "status": work_order.status,
        "assignee": work_order.assignee,
        "reporter": work_order.reporter,
        "due_at": iso(work_order.due_at),
        "closed_at": iso(work_order.closed_at),
        "resolution": work_order.resolution,
        "created_at": iso(work_order.created_at),
        "updated_at": iso(work_order.updated_at),
    }


def get_work_order_or_404(db: Session, work_order_id: uuid.UUID) -> WorkOrder:
    work_order = db.get(WorkOrder, work_order_id)
    if work_order is None:
        raise NotFoundError("工单不存在", details={"work_order_id": str(work_order_id)})
    return work_order


def get_work_order_detail(db: Session, work_order_id: uuid.UUID) -> dict[str, Any]:
    work_order = get_work_order_or_404(db, work_order_id)
    asset = db.get(Asset, work_order.asset_id) if work_order.asset_id else None
    alert = db.get(MonitorAlert, work_order.alert_id) if work_order.alert_id else None
    incidents = db.scalars(
        select(Incident)
        .where(Incident.work_order_id == work_order.id)
        .order_by(Incident.created_at.desc())
    ).all()
    return {
        **_payload(work_order, asset=asset, alert_title=alert.title if alert else None),
        "incidents": [_incident_payload(incident) for incident in incidents],
    }


def list_work_orders(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    work_order_type: str | None = None,
    asset_id: uuid.UUID | None = None,
    assignee: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                WorkOrder.code.ilike(pattern),
                WorkOrder.title.ilike(pattern),
                WorkOrder.assignee.ilike(pattern),
            )
        )
    if status:
        filters.append(WorkOrder.status == status)
    if priority:
        filters.append(WorkOrder.priority == priority)
    if work_order_type:
        filters.append(WorkOrder.work_order_type == work_order_type)
    if asset_id is not None:
        filters.append(WorkOrder.asset_id == asset_id)
    if assignee:
        filters.append(WorkOrder.assignee == assignee)

    base = (
        select(WorkOrder, Asset, MonitorAlert.title)
        .outerjoin(Asset, WorkOrder.asset_id == Asset.id)
        .outerjoin(MonitorAlert, WorkOrder.alert_id == MonitorAlert.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(WorkOrder.created_at.desc()).offset(params.offset).limit(params.limit)
    ).all()
    items = [
        _payload(work_order, asset=asset, alert_title=alert_title)
        for work_order, asset, alert_title in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def _generate_code(db: Session) -> str:
    """生成工单号：WO-日期-随机后缀，冲突时重试。"""
    for _ in range(5):
        code = f"WO-{datetime.now(UTC):%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
        if db.scalar(select(WorkOrder.id).where(WorkOrder.code == code)) is None:
            return code
    raise ConflictError("工单号生成冲突，请重试")


def create_work_order(
    db: Session, payload: WorkOrderCreate, *, operator: str | None = None
) -> dict[str, Any]:
    if payload.code:
        if db.scalar(select(WorkOrder.id).where(WorkOrder.code == payload.code)) is not None:
            raise ConflictError("工单编码已存在", details={"code": payload.code})
        code = payload.code
    else:
        code = _generate_code(db)

    ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")
    if payload.alert_id is not None:
        ensure_exists(db, MonitorAlert, payload.alert_id, "告警不存在", "alert_id")
        existing = db.scalar(select(WorkOrder.id).where(WorkOrder.alert_id == payload.alert_id))
        if existing is not None:
            raise ConflictError(
                "该告警已转过工单",
                details={"alert_id": str(payload.alert_id), "work_order_id": str(existing)},
            )

    work_order = WorkOrder(
        code=code,
        asset_id=payload.asset_id,
        alert_id=payload.alert_id,
        work_order_type=payload.work_order_type,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        status="OPEN",
        assignee=payload.assignee,
        reporter=operator,
        due_at=payload.due_at,
    )
    db.add(work_order)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="itsm.work_order",
        business_id=str(work_order.id),
        new_value={
            "code": work_order.code,
            "title": work_order.title,
            "priority": work_order.priority,
            "status": work_order.status,
        },
        reason="新建工单",
    )
    return get_work_order_detail(db, work_order.id)


def update_work_order(
    db: Session,
    work_order_id: uuid.UUID,
    payload: WorkOrderUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    work_order = get_work_order_or_404(db, work_order_id)
    if work_order.status in ("CLOSED", "CANCELLED"):
        raise ConflictError(
            "已关闭或取消的工单不可修改", details={"status": work_order.status}
        )
    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(
        work_order, payload, required={"title", "priority"}, old_value=old_value, new_value=new_value
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="itsm.work_order",
        business_id=str(work_order.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新工单信息",
    )
    return get_work_order_detail(db, work_order.id)


def transition_work_order(
    db: Session,
    work_order_id: uuid.UUID,
    payload: WorkOrderTransition,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    work_order = get_work_order_or_404(db, work_order_id)
    current = work_order.status
    target = payload.status
    if target == current:
        raise ValidationAppError("工单已处于目标状态", details={"status": current})
    if target not in WORK_ORDER_TRANSITIONS.get(current, frozenset()):
        raise ValidationAppError(
            "不允许的工单状态迁移",
            details={"from": current, "to": target, "allowed": sorted(WORK_ORDER_TRANSITIONS[current])},
        )

    if payload.assignee:
        work_order.assignee = payload.assignee
    if target == "ASSIGNED" and not work_order.assignee:
        raise ValidationAppError("指派工单必须指定处理人", details={"field": "assignee"})
    if target == "CLOSED":
        resolution = payload.resolution or work_order.resolution
        if not resolution:
            raise ValidationAppError("关闭工单必须填写处理结果", details={"field": "resolution"})
        work_order.resolution = resolution
        work_order.closed_at = datetime.now(UTC)

    work_order.status = target
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="itsm.work_order",
        business_id=str(work_order.id),
        old_value={"status": current},
        new_value={"status": target, "note": payload.note},
        reason="工单状态流转",
    )
    return get_work_order_detail(db, work_order.id)


def work_order_summary(db: Session) -> dict[str, Any]:
    by_status = {
        status: count
        for status, count in db.execute(
            select(WorkOrder.status, func.count(WorkOrder.id)).group_by(WorkOrder.status)
        ).all()
    }
    by_priority = {
        priority: count
        for priority, count in db.execute(
            select(WorkOrder.priority, func.count(WorkOrder.id)).group_by(WorkOrder.priority)
        ).all()
    }
    overdue = db.scalar(
        select(func.count(WorkOrder.id)).where(
            WorkOrder.due_at.is_not(None),
            WorkOrder.due_at < datetime.now(UTC),
            WorkOrder.status.not_in(("CLOSED", "CANCELLED")),
        )
    ) or 0
    return {
        "total": db.scalar(select(func.count(WorkOrder.id))) or 0,
        "by_status": by_status,
        "by_priority": by_priority,
        "overdue": overdue,
    }
