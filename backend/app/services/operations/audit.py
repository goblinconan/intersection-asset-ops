"""审计日志查询：按操作人、类型、业务对象与时间范围筛选。"""

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog
from app.schemas.pagination import Page, PageParams
from app.services.catalog.common import iso, like, text


def audit_payload(log: AuditLog) -> dict[str, Any]:
    return {
        "id": log.id,
        "operator_id": log.operator_id,
        "operator_name": log.operator_name,
        "operation_type": log.operation_type,
        "business_type": log.business_type,
        "business_id": log.business_id,
        "old_value": log.old_value,
        "new_value": log.new_value,
        "operation_reason": log.operation_reason,
        "client_ip": text(log.client_ip),
        "request_id": log.request_id,
        "created_at": iso(log.created_at),
    }


def list_audit_logs(
    db: Session,
    *,
    params: PageParams,
    operator: str | None = None,
    operation_type: str | None = None,
    business_type: str | None = None,
    business_id: str | None = None,
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
) -> Page:
    filters = []
    if operator:
        filters.append(AuditLog.operator_name.ilike(like(operator)))
    if operation_type:
        filters.append(AuditLog.operation_type == operation_type)
    if business_type:
        filters.append(AuditLog.business_type == business_type)
    if business_id:
        filters.append(AuditLog.business_id == business_id)
    if started_at is not None:
        filters.append(AuditLog.created_at >= started_at)
    if ended_at is not None:
        filters.append(AuditLog.created_at <= ended_at)

    total = db.scalar(select(func.count(AuditLog.id)).where(*filters)) or 0
    logs = db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[audit_payload(log) for log in logs],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )
