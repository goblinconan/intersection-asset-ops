"""资产台账服务：查询、建档、更新、状态迁移、领用与归还。

所有写操作都会写入审计日志与资产生命周期事件，保证追溯链完整。
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    ASSET_STATUSES,
    ASSET_TRANSITIONS,
    Asset,
    AssetAssignment,
    AssetCategory,
    AssetLifecycleEvent,
    DeviceModel,
    OrgOrganization,
    Rack,
    Room,
    Site,
)
from app.schemas.asset_master import (
    AssetAssign,
    AssetCreate,
    AssetReturn,
    AssetTransition,
    AssetUpdate,
)
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _event_payload(event: AssetLifecycleEvent) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "event_type": event.event_type,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "operator": event.operator,
        "reason": event.reason,
        "occurred_at": iso(event.occurred_at),
    }


def _assignment_payload(assignment: AssetAssignment, org_name: str | None = None) -> dict[str, Any]:
    return {
        "id": str(assignment.id),
        "asset_id": str(assignment.asset_id),
        "org_id": str(assignment.org_id) if assignment.org_id else None,
        "org_name": org_name,
        "custodian": assignment.custodian,
        "status": assignment.status,
        "assigned_at": iso(assignment.assigned_at),
        "returned_at": iso(assignment.returned_at),
        "note": assignment.note,
    }


def _asset_payload(
    asset: Asset,
    *,
    category_name: str | None = None,
    model_label: str | None = None,
    site_name: str | None = None,
    room_name: str | None = None,
    rack_name: str | None = None,
    organization_name: str | None = None,
    active_assignment: AssetAssignment | None = None,
) -> dict[str, Any]:
    return {
        "id": str(asset.id),
        "asset_no": asset.asset_no,
        "name": asset.name,
        "serial_no": asset.serial_no,
        "category_id": str(asset.category_id) if asset.category_id else None,
        "category_name": category_name,
        "model_id": str(asset.model_id) if asset.model_id else None,
        "model_label": model_label,
        "site_id": str(asset.site_id) if asset.site_id else None,
        "site_name": site_name,
        "room_id": str(asset.room_id) if asset.room_id else None,
        "room_name": room_name,
        "rack_id": str(asset.rack_id) if asset.rack_id else None,
        "rack_name": rack_name,
        "organization_id": str(asset.organization_id) if asset.organization_id else None,
        "organization_name": organization_name,
        "status": asset.status,
        "purchased_at": iso(asset.purchased_at),
        "warranty_end": iso(asset.warranty_end),
        "installed_at": iso(asset.installed_at),
        "description": asset.description,
        "custodian": active_assignment.custodian if active_assignment else None,
        "created_at": iso(asset.created_at),
        "updated_at": iso(asset.updated_at),
    }


def _add_event(
    db: Session,
    asset: Asset,
    event_type: str,
    *,
    operator: str | None,
    from_status: str | None = None,
    to_status: str | None = None,
    reason: str | None = None,
) -> None:
    db.add(
        AssetLifecycleEvent(
            asset_id=asset.id,
            event_type=event_type,
            from_status=from_status,
            to_status=to_status,
            operator=operator,
            reason=reason,
        )
    )


def _model_label(db: Session, model_id: uuid.UUID | None) -> str | None:
    if model_id is None:
        return None
    model = db.get(DeviceModel, model_id)
    return f"{model.vendor} {model.model}" if model else None


def list_assets(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    site_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    model_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                Asset.asset_no.ilike(pattern),
                Asset.name.ilike(pattern),
                Asset.serial_no.ilike(pattern),
            )
        )
    if site_id is not None:
        filters.append(Asset.site_id == site_id)
    if category_id is not None:
        filters.append(Asset.category_id == category_id)
    if model_id is not None:
        filters.append(Asset.model_id == model_id)
    if organization_id is not None:
        filters.append(Asset.organization_id == organization_id)
    if status:
        filters.append(Asset.status == status)

    total = db.scalar(select(func.count(Asset.id)).where(*filters)) or 0

    room_name = Room.name
    rack_name = Rack.name
    rows = db.execute(
        select(
            Asset,
            AssetCategory.name,
            DeviceModel.vendor,
            DeviceModel.model,
            Site.name,
            room_name,
            rack_name,
            OrgOrganization.name,
            AssetAssignment,
        )
        .outerjoin(AssetCategory, Asset.category_id == AssetCategory.id)
        .outerjoin(DeviceModel, Asset.model_id == DeviceModel.id)
        .outerjoin(Site, Asset.site_id == Site.id)
        .outerjoin(Room, Asset.room_id == Room.id)
        .outerjoin(Rack, Asset.rack_id == Rack.id)
        .outerjoin(OrgOrganization, Asset.organization_id == OrgOrganization.id)
        .outerjoin(
            AssetAssignment,
            (AssetAssignment.asset_id == Asset.id) & (AssetAssignment.status == "ACTIVE"),
        )
        .where(*filters)
        .order_by(Asset.asset_no)
        .offset(params.offset)
        .limit(params.limit)
    ).all()

    items = []
    for row in rows:
        asset, category_name, vendor, model, site_name, room_label, rack_label, org_name, assignment = row
        items.append(
            _asset_payload(
                asset,
                category_name=category_name,
                model_label=f"{vendor} {model}" if vendor and model else None,
                site_name=site_name,
                room_name=room_label,
                rack_name=rack_label,
                organization_name=org_name,
                active_assignment=assignment,
            )
        )
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def get_asset_detail(db: Session, asset_id: uuid.UUID) -> dict[str, Any]:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise NotFoundError("资产不存在", details={"asset_id": str(asset_id)})

    category_name = None
    if asset.category_id:
        category = db.get(AssetCategory, asset.category_id)
        category_name = category.name if category else None
    site_name = None
    if asset.site_id:
        site = db.get(Site, asset.site_id)
        site_name = site.name if site else None
    room_name = None
    if asset.room_id:
        room = db.get(Room, asset.room_id)
        room_name = room.name if room else None
    rack_name = None
    if asset.rack_id:
        rack = db.get(Rack, asset.rack_id)
        rack_name = rack.name if rack else None
    organization_name = None
    if asset.organization_id:
        org = db.get(OrgOrganization, asset.organization_id)
        organization_name = org.name if org else None

    events = db.scalars(
        select(AssetLifecycleEvent)
        .where(AssetLifecycleEvent.asset_id == asset.id)
        .order_by(AssetLifecycleEvent.occurred_at.desc())
    ).all()
    assignment_rows = db.execute(
        select(AssetAssignment, OrgOrganization.name)
        .outerjoin(OrgOrganization, AssetAssignment.org_id == OrgOrganization.id)
        .where(AssetAssignment.asset_id == asset.id)
        .order_by(AssetAssignment.assigned_at.desc())
    ).all()
    active_assignment = next((row[0] for row in assignment_rows if row[0].status == "ACTIVE"), None)

    payload = _asset_payload(
        asset,
        category_name=category_name,
        model_label=_model_label(db, asset.model_id),
        site_name=site_name,
        room_name=room_name,
        rack_name=rack_name,
        organization_name=organization_name,
        active_assignment=active_assignment,
    )
    payload["allowed_transitions"] = sorted(ASSET_TRANSITIONS.get(asset.status, frozenset()))
    payload["events"] = [_event_payload(event) for event in events]
    payload["assignments"] = [
        _assignment_payload(assignment, org_name) for assignment, org_name in assignment_rows
    ]
    return payload


def create_asset(db: Session, payload: AssetCreate, *, operator: str | None = None) -> dict[str, Any]:
    if db.scalar(select(Asset.id).where(Asset.asset_no == payload.asset_no)) is not None:
        raise ConflictError("资产编号已存在", details={"asset_no": payload.asset_no})
    ensure_exists(db, AssetCategory, payload.category_id, "设备分类不存在", "category_id")
    ensure_exists(db, DeviceModel, payload.model_id, "设备型号不存在", "model_id")
    ensure_exists(db, Site, payload.site_id, "路口不存在", "site_id")
    ensure_exists(db, Room, payload.room_id, "机房不存在", "room_id")
    ensure_exists(db, Rack, payload.rack_id, "机柜不存在", "rack_id")
    ensure_exists(db, OrgOrganization, payload.organization_id, "所属组织不存在", "organization_id")

    asset = Asset(
        asset_no=payload.asset_no,
        name=payload.name,
        serial_no=payload.serial_no,
        category_id=payload.category_id,
        model_id=payload.model_id,
        site_id=payload.site_id,
        room_id=payload.room_id,
        rack_id=payload.rack_id,
        organization_id=payload.organization_id,
        purchased_at=payload.purchased_at,
        warranty_end=payload.warranty_end,
        description=payload.description,
        status="DRAFT",
    )
    db.add(asset)
    db.flush()
    _add_event(db, asset, "CREATE", operator=operator, to_status=asset.status, reason="资产建档")
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="asset.asset",
        business_id=str(asset.id),
        new_value={"asset_no": asset.asset_no, "name": asset.name, "status": asset.status},
        reason="新建资产",
    )
    db.flush()
    return get_asset_detail(db, asset.id)


def update_asset(
    db: Session, asset_id: uuid.UUID, payload: AssetUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise NotFoundError("资产不存在", details={"asset_id": str(asset_id)})
    ensure_exists(db, AssetCategory, payload.category_id, "设备分类不存在", "category_id")
    ensure_exists(db, DeviceModel, payload.model_id, "设备型号不存在", "model_id")
    ensure_exists(db, Site, payload.site_id, "路口不存在", "site_id")
    ensure_exists(db, Room, payload.room_id, "机房不存在", "room_id")
    ensure_exists(db, Rack, payload.rack_id, "机柜不存在", "rack_id")
    ensure_exists(db, OrgOrganization, payload.organization_id, "所属组织不存在", "organization_id")

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(asset, payload, required={"name"}, old_value=old_value, new_value=new_value)
    _add_event(db, asset, "UPDATE", operator=operator, reason="更新资产信息")
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="asset.asset",
        business_id=str(asset.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新资产信息",
    )
    db.flush()
    return get_asset_detail(db, asset.id)


def transition_asset(
    db: Session,
    asset_id: uuid.UUID,
    payload: AssetTransition,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise NotFoundError("资产不存在", details={"asset_id": str(asset_id)})

    from_status = asset.status
    to_status = payload.to_status
    if to_status not in ASSET_STATUSES:
        raise ValidationAppError("目标状态非法", details={"to_status": to_status})
    if to_status == from_status:
        raise ValidationAppError("资产已处于目标状态", details={"status": from_status})
    allowed = ASSET_TRANSITIONS.get(from_status, frozenset())
    if to_status not in allowed:
        raise ValidationAppError(
            f"不允许从 {from_status} 迁移到 {to_status}",
            details={"from_status": from_status, "allowed": sorted(allowed)},
        )

    asset.status = to_status
    if to_status == "ACTIVE" and asset.installed_at is None:
        asset.installed_at = datetime.now(UTC)
    _add_event(
        db,
        asset,
        "TRANSITION",
        operator=operator,
        from_status=from_status,
        to_status=to_status,
        reason=payload.reason,
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="asset.asset",
        business_id=str(asset.id),
        old_value={"status": from_status},
        new_value={"status": to_status},
        reason=payload.reason,
    )
    db.flush()
    return get_asset_detail(db, asset.id)


def assign_asset(
    db: Session, asset_id: uuid.UUID, payload: AssetAssign, *, operator: str | None = None
) -> dict[str, Any]:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise NotFoundError("资产不存在", details={"asset_id": str(asset_id)})
    if asset.status != "IN_STOCK":
        raise ValidationAppError(
            "仅库存状态资产可领用", details={"status": asset.status, "required": "IN_STOCK"}
        )
    ensure_exists(db, OrgOrganization, payload.org_id, "所属组织不存在", "org_id")
    active = db.scalar(
        select(AssetAssignment.id).where(
            AssetAssignment.asset_id == asset.id, AssetAssignment.status == "ACTIVE"
        )
    )
    if active is not None:
        raise ConflictError("资产已存在有效领用记录", details={"asset_id": str(asset_id)})

    assignment = AssetAssignment(
        asset_id=asset.id,
        org_id=payload.org_id,
        custodian=payload.custodian,
        status="ACTIVE",
        note=payload.note,
    )
    db.add(assignment)
    from_status = asset.status
    asset.status = "ASSIGNED"
    _add_event(
        db,
        asset,
        "ASSIGN",
        operator=operator,
        from_status=from_status,
        to_status=asset.status,
        reason=payload.note or "资产领用",
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="ASSIGN",
        business_type="asset.asset",
        business_id=str(asset.id),
        old_value={"status": from_status},
        new_value={
            "status": asset.status,
            "org_id": str(payload.org_id) if payload.org_id else None,
            "custodian": payload.custodian,
        },
        reason="资产领用",
    )
    db.flush()
    return get_asset_detail(db, asset.id)


def return_asset(
    db: Session, asset_id: uuid.UUID, payload: AssetReturn, *, operator: str | None = None
) -> dict[str, Any]:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise NotFoundError("资产不存在", details={"asset_id": str(asset_id)})
    if asset.status != "ASSIGNED":
        raise ValidationAppError(
            "仅已领用资产可归还", details={"status": asset.status, "required": "ASSIGNED"}
        )
    assignment = db.scalar(
        select(AssetAssignment).where(
            AssetAssignment.asset_id == asset.id, AssetAssignment.status == "ACTIVE"
        )
    )
    if assignment is None:
        raise ConflictError("资产没有有效领用记录", details={"asset_id": str(asset_id)})

    assignment.status = "RETURNED"
    assignment.returned_at = datetime.now(UTC)
    if payload.note:
        assignment.note = payload.note
    from_status = asset.status
    asset.status = "IN_STOCK"
    _add_event(
        db,
        asset,
        "RETURN",
        operator=operator,
        from_status=from_status,
        to_status=asset.status,
        reason=payload.note or "资产归还",
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="RETURN",
        business_type="asset.asset",
        business_id=str(asset.id),
        old_value={"status": from_status, "assignment_id": str(assignment.id)},
        new_value={"status": asset.status},
        reason=payload.note or "资产归还",
    )
    db.flush()
    return get_asset_detail(db, asset.id)


def asset_options(db: Session, *, status: str | None = None) -> list[dict[str, Any]]:
    stmt = select(Asset.id, Asset.asset_no, Asset.name, Asset.status)
    if status:
        stmt = stmt.where(Asset.status == status)
    rows = db.execute(stmt.order_by(Asset.asset_no)).all()
    return [
        {"id": str(row.id), "asset_no": row.asset_no, "name": row.name, "status": row.status} for row in rows
    ]


def asset_summary(db: Session) -> dict[str, Any]:
    """资产总览：总量、状态分布与分类分布。"""
    total = db.scalar(select(func.count(Asset.id))) or 0
    by_status = {
        status: int(count)
        for status, count in db.execute(
            select(Asset.status, func.count(Asset.id)).group_by(Asset.status)
        ).all()
    }
    by_category = {
        str(category_id): int(count)
        for category_id, count in db.execute(
            select(Asset.category_id, func.count(Asset.id)).group_by(Asset.category_id)
        ).all()
    }
    return {"total": int(total), "by_status": by_status, "by_category": by_category}
