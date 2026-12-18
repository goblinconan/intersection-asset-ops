"""监控源管理：接入配置的增查改与关联统计。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import MonitorAlert, MonitorAssetMapping, MonitorSource, MonitorStatusSnapshot
from app.schemas.monitoring import SourceCreate, SourceUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(source: MonitorSource) -> dict[str, Any]:
    return {
        "id": str(source.id),
        "code": source.code,
        "name": source.name,
        "source_type": source.source_type,
        "endpoint": source.endpoint,
        "status": source.status,
        "description": source.description,
        "created_at": iso(source.created_at),
        "updated_at": iso(source.updated_at),
    }


def _counts(db: Session, source_id: uuid.UUID) -> dict[str, int]:
    return {
        "mapping_count": db.scalar(
            select(func.count(MonitorAssetMapping.id)).where(
                MonitorAssetMapping.source_id == source_id
            )
        )
        or 0,
        "snapshot_count": db.scalar(
            select(func.count(MonitorStatusSnapshot.id)).where(
                MonitorStatusSnapshot.source_id == source_id
            )
        )
        or 0,
        "alert_count": db.scalar(
            select(func.count(MonitorAlert.id)).where(MonitorAlert.source_id == source_id)
        )
        or 0,
    }


def get_source_or_404(db: Session, source_id: uuid.UUID) -> MonitorSource:
    source = db.get(MonitorSource, source_id)
    if source is None:
        raise NotFoundError("监控源不存在", details={"source_id": str(source_id)})
    return source


def get_source_detail(db: Session, source_id: uuid.UUID) -> dict[str, Any]:
    source = get_source_or_404(db, source_id)
    return {**_payload(source), **_counts(db, source.id)}


def list_sources(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    source_type: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                MonitorSource.code.ilike(pattern),
                MonitorSource.name.ilike(pattern),
                MonitorSource.endpoint.ilike(pattern),
            )
        )
    if status:
        filters.append(MonitorSource.status == status)
    if source_type:
        filters.append(MonitorSource.source_type == source_type)

    total = db.scalar(select(func.count(MonitorSource.id)).where(*filters)) or 0
    mapping_count = (
        select(func.count(MonitorAssetMapping.id))
        .where(MonitorAssetMapping.source_id == MonitorSource.id)
        .correlate(MonitorSource)
        .scalar_subquery()
    )
    alert_count = (
        select(func.count(MonitorAlert.id))
        .where(MonitorAlert.source_id == MonitorSource.id)
        .correlate(MonitorSource)
        .scalar_subquery()
    )
    rows = db.execute(
        select(MonitorSource, mapping_count, alert_count)
        .where(*filters)
        .order_by(MonitorSource.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        {**_payload(source), "mapping_count": mappings, "alert_count": alerts}
        for source, mappings, alerts in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def create_source(db: Session, payload: SourceCreate, *, operator: str | None = None) -> dict[str, Any]:
    if db.scalar(select(MonitorSource.id).where(MonitorSource.code == payload.code)) is not None:
        raise ConflictError("监控源编码已存在", details={"code": payload.code})
    source = MonitorSource(**payload.model_dump())
    db.add(source)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="monitoring.source",
        business_id=str(source.id),
        new_value={"code": source.code, "name": source.name, "source_type": source.source_type},
        reason="新建监控源",
    )
    return get_source_detail(db, source.id)


def update_source(
    db: Session, source_id: uuid.UUID, payload: SourceUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    source = get_source_or_404(db, source_id)
    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(source, payload, required={"name", "status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="monitoring.source",
        business_id=str(source.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新监控源",
    )
    return get_source_detail(db, source.id)


def source_options(db: Session) -> list[dict[str, Any]]:
    sources = db.scalars(
        select(MonitorSource).where(MonitorSource.status == "ACTIVE").order_by(MonitorSource.code)
    ).all()
    return [
        {
            "id": str(source.id),
            "code": source.code,
            "name": source.name,
            "source_type": source.source_type,
        }
        for source in sources
    ]
