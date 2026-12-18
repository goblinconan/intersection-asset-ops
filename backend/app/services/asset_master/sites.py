"""路口与位置维护：路口、机房、机柜。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import Asset, OrgOrganization, OrgRegion, Rack, Room, Site
from app.schemas.asset_master import (
    RackCreate,
    RackUpdate,
    RoomCreate,
    RoomUpdate,
    SiteCreate,
    SiteUpdate,
)
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists, json_value
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _rack_payload(rack: Rack) -> dict[str, Any]:
    return {
        "id": str(rack.id),
        "room_id": str(rack.room_id),
        "rack_code": rack.rack_code,
        "name": rack.name,
        "u_height": rack.u_height,
        "status": rack.status,
        "description": rack.description,
        "created_at": iso(rack.created_at),
        "updated_at": iso(rack.updated_at),
    }


def _room_payload(room: Room, racks: list[Rack] | None = None) -> dict[str, Any]:
    payload = {
        "id": str(room.id),
        "site_id": str(room.site_id),
        "room_code": room.room_code,
        "name": room.name,
        "floor": room.floor,
        "status": room.status,
        "description": room.description,
        "created_at": iso(room.created_at),
        "updated_at": iso(room.updated_at),
    }
    if racks is not None:
        payload["racks"] = [_rack_payload(rack) for rack in racks]
    return payload


def _site_payload(
    site: Site,
    *,
    region_name: str | None = None,
    organization_name: str | None = None,
    room_count: int = 0,
    asset_count: int = 0,
) -> dict[str, Any]:
    return {
        "id": str(site.id),
        "code": site.code,
        "name": site.name,
        "region_id": str(site.region_id) if site.region_id else None,
        "region_name": region_name,
        "organization_id": str(site.organization_id) if site.organization_id else None,
        "organization_name": organization_name,
        "address": site.address,
        "longitude": json_value(site.longitude),
        "latitude": json_value(site.latitude),
        "status": site.status,
        "description": site.description,
        "room_count": room_count,
        "asset_count": asset_count,
        "created_at": iso(site.created_at),
        "updated_at": iso(site.updated_at),
    }


def list_sites(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    region_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(Site.code.ilike(pattern), Site.name.ilike(pattern)))
    if region_id is not None:
        filters.append(Site.region_id == region_id)
    if organization_id is not None:
        filters.append(Site.organization_id == organization_id)
    if status:
        filters.append(Site.status == status)

    total = db.scalar(select(func.count(Site.id)).where(*filters)) or 0

    room_count = select(func.count(Room.id)).where(Room.site_id == Site.id).correlate(Site).scalar_subquery()
    asset_count = (
        select(func.count(Asset.id)).where(Asset.site_id == Site.id).correlate(Site).scalar_subquery()
    )

    rows = db.execute(
        select(
            Site,
            OrgRegion.name,
            OrgOrganization.name,
            room_count.label("room_count"),
            asset_count.label("asset_count"),
        )
        .outerjoin(OrgRegion, Site.region_id == OrgRegion.id)
        .outerjoin(OrgOrganization, Site.organization_id == OrgOrganization.id)
        .where(*filters)
        .order_by(Site.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()

    items = [
        _site_payload(
            site,
            region_name=region_name,
            organization_name=org_name,
            room_count=int(rooms or 0),
            asset_count=int(assets or 0),
        )
        for site, region_name, org_name, rooms, assets in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def get_site_detail(db: Session, site_id: uuid.UUID) -> dict[str, Any]:
    site = db.get(Site, site_id)
    if site is None:
        raise NotFoundError("路口不存在", details={"site_id": str(site_id)})

    region_name = None
    if site.region_id:
        region = db.get(OrgRegion, site.region_id)
        region_name = region.name if region else None
    organization_name = None
    if site.organization_id:
        org = db.get(OrgOrganization, site.organization_id)
        organization_name = org.name if org else None

    room_rows = db.scalars(select(Room).where(Room.site_id == site.id).order_by(Room.room_code)).all()
    rack_rows = (
        db.scalars(
            select(Rack).where(Rack.room_id.in_([room.id for room in room_rows])).order_by(Rack.rack_code)
        ).all()
        if room_rows
        else []
    )
    racks_by_room: dict[uuid.UUID, list[Rack]] = {}
    for rack in rack_rows:
        racks_by_room.setdefault(rack.room_id, []).append(rack)

    asset_total = db.scalar(select(func.count(Asset.id)).where(Asset.site_id == site.id)) or 0
    status_rows = db.execute(
        select(Asset.status, func.count(Asset.id)).where(Asset.site_id == site.id).group_by(Asset.status)
    ).all()

    payload = _site_payload(
        site,
        region_name=region_name,
        organization_name=organization_name,
        room_count=len(room_rows),
        asset_count=int(asset_total),
    )
    payload["rooms"] = [_room_payload(room, racks_by_room.get(room.id, [])) for room in room_rows]
    payload["asset_summary"] = {
        "total": int(asset_total),
        "by_status": {status: int(count) for status, count in status_rows},
    }
    return payload


def create_site(db: Session, payload: SiteCreate, *, operator: str | None = None) -> dict[str, Any]:
    if db.scalar(select(Site.id).where(Site.code == payload.code)) is not None:
        raise ConflictError("路口编码已存在", details={"code": payload.code})
    ensure_exists(db, OrgRegion, payload.region_id, "所属区域不存在", "region_id")
    ensure_exists(db, OrgOrganization, payload.organization_id, "所属组织不存在", "organization_id")

    site = Site(
        code=payload.code,
        name=payload.name,
        region_id=payload.region_id,
        organization_id=payload.organization_id,
        address=payload.address,
        longitude=payload.longitude,
        latitude=payload.latitude,
        status=payload.status,
        description=payload.description,
    )
    db.add(site)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="site.site",
        business_id=str(site.id),
        new_value={"code": site.code, "name": site.name, "status": site.status},
        reason="新建路口",
    )
    return get_site_detail(db, site.id)


def update_site(
    db: Session, site_id: uuid.UUID, payload: SiteUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    site = db.get(Site, site_id)
    if site is None:
        raise NotFoundError("路口不存在", details={"site_id": str(site_id)})
    ensure_exists(db, OrgRegion, payload.region_id, "所属区域不存在", "region_id")
    ensure_exists(db, OrgOrganization, payload.organization_id, "所属组织不存在", "organization_id")

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(site, payload, required={"name", "status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="site.site",
        business_id=str(site.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新路口基础信息",
    )
    return get_site_detail(db, site.id)


def list_rooms(db: Session, site_id: uuid.UUID) -> list[dict[str, Any]]:
    if db.get(Site, site_id) is None:
        raise NotFoundError("路口不存在", details={"site_id": str(site_id)})
    rooms = db.scalars(select(Room).where(Room.site_id == site_id).order_by(Room.room_code)).all()
    if not rooms:
        return []
    racks = db.scalars(
        select(Rack).where(Rack.room_id.in_([room.id for room in rooms])).order_by(Rack.rack_code)
    ).all()
    racks_by_room: dict[uuid.UUID, list[Rack]] = {}
    for rack in racks:
        racks_by_room.setdefault(rack.room_id, []).append(rack)
    return [_room_payload(room, racks_by_room.get(room.id, [])) for room in rooms]


def create_room(
    db: Session, site_id: uuid.UUID, payload: RoomCreate, *, operator: str | None = None
) -> dict[str, Any]:
    if db.get(Site, site_id) is None:
        raise NotFoundError("路口不存在", details={"site_id": str(site_id)})
    exists = db.scalar(select(Room.id).where(Room.site_id == site_id, Room.room_code == payload.room_code))
    if exists is not None:
        raise ConflictError("该路口下机房编码已存在", details={"room_code": payload.room_code})

    room = Room(
        site_id=site_id,
        room_code=payload.room_code,
        name=payload.name,
        floor=payload.floor,
        status=payload.status,
        description=payload.description,
    )
    db.add(room)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="site.room",
        business_id=str(room.id),
        new_value={"site_id": str(site_id), "room_code": room.room_code},
        reason="新建机房",
    )
    return _room_payload(room, [])


def update_room(
    db: Session,
    site_id: uuid.UUID,
    room_id: uuid.UUID,
    payload: RoomUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    room = db.get(Room, room_id)
    if room is None or room.site_id != site_id:
        raise NotFoundError("机房不存在", details={"room_id": str(room_id)})
    if payload.room_code and payload.room_code != room.room_code:
        exists = db.scalar(
            select(Room.id).where(
                Room.site_id == site_id, Room.room_code == payload.room_code, Room.id != room_id
            )
        )
        if exists is not None:
            raise ConflictError("该路口下机房编码已存在", details={"room_code": payload.room_code})

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(room, payload, required={"room_code", "status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="site.room",
        business_id=str(room.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新机房",
    )
    racks = db.scalars(select(Rack).where(Rack.room_id == room.id).order_by(Rack.rack_code)).all()
    return _room_payload(room, list(racks))


def create_rack(
    db: Session,
    site_id: uuid.UUID,
    room_id: uuid.UUID,
    payload: RackCreate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    room = db.get(Room, room_id)
    if room is None or room.site_id != site_id:
        raise NotFoundError("机房不存在", details={"room_id": str(room_id)})
    exists = db.scalar(select(Rack.id).where(Rack.room_id == room_id, Rack.rack_code == payload.rack_code))
    if exists is not None:
        raise ConflictError("该机房下机柜编码已存在", details={"rack_code": payload.rack_code})

    rack = Rack(
        room_id=room_id,
        rack_code=payload.rack_code,
        name=payload.name,
        u_height=payload.u_height,
        status=payload.status,
        description=payload.description,
    )
    db.add(rack)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="site.rack",
        business_id=str(rack.id),
        new_value={"room_id": str(room_id), "rack_code": rack.rack_code},
        reason="新建机柜",
    )
    return _rack_payload(rack)


def update_rack(
    db: Session,
    site_id: uuid.UUID,
    room_id: uuid.UUID,
    rack_id: uuid.UUID,
    payload: RackUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    room = db.get(Room, room_id)
    if room is None or room.site_id != site_id:
        raise NotFoundError("机房不存在", details={"room_id": str(room_id)})
    rack = db.get(Rack, rack_id)
    if rack is None or rack.room_id != room_id:
        raise NotFoundError("机柜不存在", details={"rack_id": str(rack_id)})
    if payload.rack_code and payload.rack_code != rack.rack_code:
        exists = db.scalar(
            select(Rack.id).where(
                Rack.room_id == room_id, Rack.rack_code == payload.rack_code, Rack.id != rack_id
            )
        )
        if exists is not None:
            raise ConflictError("该机房下机柜编码已存在", details={"rack_code": payload.rack_code})

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(
        rack, payload, required={"rack_code", "u_height", "status"}, old_value=old_value, new_value=new_value
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="site.rack",
        business_id=str(rack.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新机柜",
    )
    return _rack_payload(rack)


def site_options(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(
        select(Site.id, Site.code, Site.name)
        .where(Site.status.in_(("PLANNING", "ACTIVE")))
        .order_by(Site.code)
    ).all()
    return [{"id": str(row.id), "code": row.code, "name": row.name} for row in rows]
