"""监控资产映射：外部监控对象与资产台账的绑定关系。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import Asset, MonitorAssetMapping, MonitorSource
from app.schemas.monitoring import MappingCreate, MappingUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(
    mapping: MonitorAssetMapping,
    *,
    asset: Asset | None = None,
    source: MonitorSource | None = None,
) -> dict[str, Any]:
    return {
        "id": str(mapping.id),
        "asset_id": str(mapping.asset_id),
        "asset_no": asset.asset_no if asset else None,
        "asset_name": asset.name if asset else None,
        "source_id": str(mapping.source_id),
        "source_code": source.code if source else None,
        "source_name": source.name if source else None,
        "external_id": mapping.external_id,
        "status": mapping.status,
        "description": mapping.description,
        "created_at": iso(mapping.created_at),
        "updated_at": iso(mapping.updated_at),
    }


def get_mapping_or_404(db: Session, mapping_id: uuid.UUID) -> MonitorAssetMapping:
    mapping = db.get(MonitorAssetMapping, mapping_id)
    if mapping is None:
        raise NotFoundError("资产映射不存在", details={"mapping_id": str(mapping_id)})
    return mapping


def get_mapping_detail(db: Session, mapping_id: uuid.UUID) -> dict[str, Any]:
    mapping = get_mapping_or_404(db, mapping_id)
    return _payload(
        mapping,
        asset=db.get(Asset, mapping.asset_id),
        source=db.get(MonitorSource, mapping.source_id),
    )


def list_mappings(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    asset_id: uuid.UUID | None = None,
    source_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                MonitorAssetMapping.external_id.ilike(pattern),
                Asset.asset_no.ilike(pattern),
                Asset.name.ilike(pattern),
            )
        )
    if asset_id is not None:
        filters.append(MonitorAssetMapping.asset_id == asset_id)
    if source_id is not None:
        filters.append(MonitorAssetMapping.source_id == source_id)
    if status:
        filters.append(MonitorAssetMapping.status == status)

    base = (
        select(MonitorAssetMapping, Asset, MonitorSource)
        .outerjoin(Asset, MonitorAssetMapping.asset_id == Asset.id)
        .outerjoin(MonitorSource, MonitorAssetMapping.source_id == MonitorSource.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(MonitorAssetMapping.created_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [_payload(mapping, asset=asset, source=source) for mapping, asset, source in rows]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def create_mapping(
    db: Session, payload: MappingCreate, *, operator: str | None = None
) -> dict[str, Any]:
    ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")
    ensure_exists(db, MonitorSource, payload.source_id, "监控源不存在", "source_id")

    duplicated = db.scalar(
        select(MonitorAssetMapping.id).where(
            MonitorAssetMapping.source_id == payload.source_id,
            MonitorAssetMapping.external_id == payload.external_id,
        )
    )
    if duplicated is not None:
        raise ConflictError(
            "该监控源下外部对象已映射",
            details={"source_id": str(payload.source_id), "external_id": payload.external_id},
        )
    occupied = db.scalar(
        select(MonitorAssetMapping.id).where(
            MonitorAssetMapping.asset_id == payload.asset_id,
            MonitorAssetMapping.source_id == payload.source_id,
        )
    )
    if occupied is not None:
        raise ConflictError(
            "该资产在此监控源下已有映射",
            details={"asset_id": str(payload.asset_id), "source_id": str(payload.source_id)},
        )

    mapping = MonitorAssetMapping(**payload.model_dump())
    db.add(mapping)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="monitoring.asset_mapping",
        business_id=str(mapping.id),
        new_value={
            "asset_id": str(mapping.asset_id),
            "source_id": str(mapping.source_id),
            "external_id": mapping.external_id,
        },
        reason="新建监控资产映射",
    )
    return get_mapping_detail(db, mapping.id)


def update_mapping(
    db: Session, mapping_id: uuid.UUID, payload: MappingUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    mapping = get_mapping_or_404(db, mapping_id)
    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(mapping, payload, required={"status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="monitoring.asset_mapping",
        business_id=str(mapping.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新监控资产映射",
    )
    return get_mapping_detail(db, mapping.id)
