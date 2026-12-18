"""告警服务：幂等上报、确认、解决、转工单与统计。"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import (
    Asset,
    Incident,
    MonitorAlert,
    MonitorSource,
    WorkOrder,
)
from app.schemas.itsm import WorkOrderCreate
from app.schemas.monitoring import AlertResolve, AlertToWorkOrder, AlertUpsert
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit
from app.services.itsm.work_orders import create_work_order, get_work_order_detail


def _payload(
    alert: MonitorAlert,
    *,
    asset: Asset | None = None,
    source: MonitorSource | None = None,
    work_order: WorkOrder | None = None,
    incident: Incident | None = None,
) -> dict[str, Any]:
    return {
        "id": str(alert.id),
        "source_id": str(alert.source_id),
        "source_name": source.name if source else None,
        "asset_id": str(alert.asset_id) if alert.asset_id else None,
        "asset_no": asset.asset_no if asset else None,
        "asset_name": asset.name if asset else None,
        "external_id": alert.external_id,
        "title": alert.title,
        "severity": alert.severity,
        "status": alert.status,
        "occurred_at": iso(alert.occurred_at),
        "acknowledged_at": iso(alert.acknowledged_at),
        "acknowledged_by": alert.acknowledged_by,
        "resolved_at": iso(alert.resolved_at),
        "description": alert.description,
        "work_order_id": str(work_order.id) if work_order else None,
        "work_order_code": work_order.code if work_order else None,
        "incident_id": str(incident.id) if incident else None,
        "created_at": iso(alert.created_at),
        "updated_at": iso(alert.updated_at),
    }


def get_alert_or_404(db: Session, alert_id: uuid.UUID) -> MonitorAlert:
    alert = db.get(MonitorAlert, alert_id)
    if alert is None:
        raise NotFoundError("告警不存在", details={"alert_id": str(alert_id)})
    return alert


def get_alert_detail(db: Session, alert_id: uuid.UUID) -> dict[str, Any]:
    alert = get_alert_or_404(db, alert_id)
    asset = db.get(Asset, alert.asset_id) if alert.asset_id else None
    source = db.get(MonitorSource, alert.source_id)
    work_order = db.scalar(select(WorkOrder).where(WorkOrder.alert_id == alert.id))
    incident = db.scalar(select(Incident).where(Incident.alert_id == alert.id))
    return _payload(alert, asset=asset, source=source, work_order=work_order, incident=incident)


def list_alerts(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    asset_id: uuid.UUID | None = None,
    source_id: uuid.UUID | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                MonitorAlert.title.ilike(pattern),
                MonitorAlert.external_id.ilike(pattern),
                MonitorAlert.description.ilike(pattern),
            )
        )
    if status:
        filters.append(MonitorAlert.status == status)
    if severity:
        filters.append(MonitorAlert.severity == severity)
    if asset_id is not None:
        filters.append(MonitorAlert.asset_id == asset_id)
    if source_id is not None:
        filters.append(MonitorAlert.source_id == source_id)

    base = (
        select(MonitorAlert, Asset, MonitorSource, WorkOrder, Incident)
        .outerjoin(Asset, MonitorAlert.asset_id == Asset.id)
        .outerjoin(MonitorSource, MonitorAlert.source_id == MonitorSource.id)
        .outerjoin(WorkOrder, WorkOrder.alert_id == MonitorAlert.id)
        .outerjoin(Incident, Incident.alert_id == MonitorAlert.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(MonitorAlert.occurred_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        _payload(alert, asset=asset, source=source, work_order=work_order, incident=incident)
        for alert, asset, source, work_order, incident in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def upsert_alert(
    db: Session, payload: AlertUpsert, *, operator: str | None = None
) -> dict[str, Any]:
    """按（监控源, 外部告警号）幂等写入；已解决的同类告警再次上报时自动重新打开。"""
    ensure_exists(db, MonitorSource, payload.source_id, "监控源不存在", "source_id")
    ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")

    now = datetime.now(UTC)
    occurred_at = payload.occurred_at or now
    existing = db.scalar(
        select(MonitorAlert).where(
            MonitorAlert.source_id == payload.source_id,
            MonitorAlert.external_id == payload.external_id,
        )
    )
    if existing is None:
        alert = MonitorAlert(
            source_id=payload.source_id,
            asset_id=payload.asset_id,
            external_id=payload.external_id,
            title=payload.title,
            severity=payload.severity,
            status="OPEN",
            occurred_at=occurred_at,
            description=payload.description,
        )
        db.add(alert)
        db.flush()
        record_audit(
            db,
            operator=operator,
            operation_type="CREATE",
            business_type="monitoring.alert",
            business_id=str(alert.id),
            new_value={
                "external_id": alert.external_id,
                "title": alert.title,
                "severity": alert.severity,
            },
            reason="监控告警上报",
        )
        return {"created": True, "alert": get_alert_detail(db, alert.id)}

    old_status = existing.status
    old_severity = existing.severity
    reopened = old_status in ("RESOLVED", "CLOSED")
    existing.title = payload.title
    existing.severity = payload.severity
    existing.occurred_at = occurred_at
    if payload.asset_id is not None:
        existing.asset_id = payload.asset_id
    if payload.description is not None:
        existing.description = payload.description
    if reopened:
        existing.status = "OPEN"
        existing.resolved_at = None
        existing.acknowledged_at = None
        existing.acknowledged_by = None
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="monitoring.alert",
        business_id=str(existing.id),
        old_value={"status": old_status, "severity": old_severity},
        new_value={"status": existing.status, "severity": existing.severity, "reopened": reopened},
        reason="告警重复上报幂等更新",
    )
    return {"created": False, "alert": get_alert_detail(db, existing.id)}


def acknowledge_alert(
    db: Session, alert_id: uuid.UUID, *, operator: str | None = None
) -> dict[str, Any]:
    alert = get_alert_or_404(db, alert_id)
    if alert.status != "OPEN":
        raise ConflictError(
            "只有待确认的告警可以确认", details={"alert_id": str(alert_id), "status": alert.status}
        )
    alert.status = "ACKNOWLEDGED"
    alert.acknowledged_at = datetime.now(UTC)
    alert.acknowledged_by = operator
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="monitoring.alert",
        business_id=str(alert.id),
        old_value={"status": "OPEN"},
        new_value={"status": "ACKNOWLEDGED"},
        reason="告警确认",
    )
    return get_alert_detail(db, alert.id)


def resolve_alert(
    db: Session,
    alert_id: uuid.UUID,
    payload: AlertResolve | None = None,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    alert = get_alert_or_404(db, alert_id)
    if alert.status not in ("OPEN", "ACKNOWLEDGED"):
        raise ConflictError(
            "告警已解决或已关闭", details={"alert_id": str(alert_id), "status": alert.status}
        )
    old_status = alert.status
    alert.status = "RESOLVED"
    alert.resolved_at = datetime.now(UTC)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="monitoring.alert",
        business_id=str(alert.id),
        old_value={"status": old_status},
        new_value={"status": alert.status, "note": payload.note if payload else None},
        reason="告警解决",
    )
    return get_alert_detail(db, alert.id)


def alert_summary(db: Session) -> dict[str, Any]:
    by_status = {
        status: count
        for status, count in db.execute(
            select(MonitorAlert.status, func.count(MonitorAlert.id)).group_by(MonitorAlert.status)
        ).all()
    }
    by_severity = {
        severity: count
        for severity, count in db.execute(
            select(MonitorAlert.severity, func.count(MonitorAlert.id)).group_by(
                MonitorAlert.severity
            )
        ).all()
    }
    unresolved = by_status.get("OPEN", 0) + by_status.get("ACKNOWLEDGED", 0)
    return {
        "total": db.scalar(select(func.count(MonitorAlert.id))) or 0,
        "by_status": by_status,
        "by_severity": by_severity,
        "unresolved": unresolved,
    }


def convert_to_work_order(
    db: Session,
    alert_id: uuid.UUID,
    payload: AlertToWorkOrder,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    """告警转工单：生成故障工单与事件记录，并把待确认告警置为已确认。"""
    alert = get_alert_or_404(db, alert_id)
    if alert.status in ("RESOLVED", "CLOSED"):
        raise ConflictError(
            "已解决或已关闭的告警不能转工单",
            details={"alert_id": str(alert_id), "status": alert.status},
        )
    existing = db.scalar(select(WorkOrder).where(WorkOrder.alert_id == alert.id))
    if existing is not None:
        raise ConflictError(
            "该告警已转过工单",
            details={"alert_id": str(alert_id), "work_order_id": str(existing.id)},
        )

    work_order = create_work_order(
        db,
        WorkOrderCreate(
            asset_id=alert.asset_id,
            alert_id=alert.id,
            work_order_type=payload.work_order_type,
            title=payload.title or alert.title,
            description=payload.description or alert.description,
            priority=payload.priority,
            assignee=payload.assignee,
            due_at=payload.due_at,
        ),
        operator=operator,
    )

    incident = Incident(
        alert_id=alert.id,
        work_order_id=uuid.UUID(work_order["id"]),
        title=alert.title,
        impact=alert.description,
        status="OPEN",
    )
    db.add(incident)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="itsm.incident",
        business_id=str(incident.id),
        new_value={"alert_id": str(alert.id), "work_order_id": work_order["id"]},
        reason="告警转工单生成事件",
    )

    if alert.status == "OPEN":
        alert.status = "ACKNOWLEDGED"
        alert.acknowledged_at = datetime.now(UTC)
        alert.acknowledged_by = operator
        db.flush()
        record_audit(
            db,
            operator=operator,
            operation_type="TRANSITION",
            business_type="monitoring.alert",
            business_id=str(alert.id),
            old_value={"status": "OPEN"},
            new_value={"status": "ACKNOWLEDGED", "work_order_id": work_order["id"]},
            reason="告警转工单自动确认",
        )

    return {
        "alert": get_alert_detail(db, alert.id),
        "work_order": get_work_order_detail(db, uuid.UUID(work_order["id"])),
    }
