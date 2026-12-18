"""设备接口维护。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import Asset, TopologyInterface
from app.schemas.pagination import Page, PageParams
from app.schemas.topology import InterfaceCreate, InterfaceUpdate
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(interface: TopologyInterface, asset_name: str | None = None) -> dict[str, Any]:
    return {
        "id": str(interface.id),
        "asset_id": str(interface.asset_id),
        "asset_name": asset_name,
        "name": interface.name,
        "mac": interface.mac,
        "speed_mbps": interface.speed_mbps,
        "status": interface.status,
        "description": interface.description,
        "created_at": iso(interface.created_at),
        "updated_at": iso(interface.updated_at),
    }


def list_interfaces(
    db: Session,
    *,
    params: PageParams,
    asset_id: uuid.UUID | None = None,
    keyword: str | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if asset_id is not None:
        filters.append(TopologyInterface.asset_id == asset_id)
    if keyword:
        pattern = like(keyword)
        filters.append(or_(TopologyInterface.name.ilike(pattern), TopologyInterface.mac.ilike(pattern)))
    if status:
        filters.append(TopologyInterface.status == status)

    total = db.scalar(select(func.count(TopologyInterface.id)).where(*filters)) or 0
    rows = db.execute(
        select(TopologyInterface, Asset.name)
        .outerjoin(Asset, TopologyInterface.asset_id == Asset.id)
        .where(*filters)
        .order_by(TopologyInterface.name)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[_payload(interface, asset_name) for interface, asset_name in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def create_interface(db: Session, payload: InterfaceCreate, *, operator: str | None = None) -> dict[str, Any]:
    ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")
    exists = db.scalar(
        select(TopologyInterface.id).where(
            TopologyInterface.asset_id == payload.asset_id,
            TopologyInterface.name == payload.name,
        )
    )
    if exists is not None:
        raise ConflictError("该资产下接口名称已存在", details={"name": payload.name})
    interface = TopologyInterface(**payload.model_dump())
    db.add(interface)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="topology.interface",
        business_id=str(interface.id),
        new_value={"asset_id": str(interface.asset_id), "name": interface.name},
        reason="新建设备接口",
    )
    asset = db.get(Asset, interface.asset_id)
    return _payload(interface, asset.name if asset else None)


def update_interface(
    db: Session, interface_id: uuid.UUID, payload: InterfaceUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    interface = db.get(TopologyInterface, interface_id)
    if interface is None:
        raise NotFoundError("接口不存在", details={"interface_id": str(interface_id)})
    if payload.name and payload.name != interface.name:
        exists = db.scalar(
            select(TopologyInterface.id).where(
                TopologyInterface.asset_id == interface.asset_id,
                TopologyInterface.name == payload.name,
                TopologyInterface.id != interface_id,
            )
        )
        if exists is not None:
            raise ConflictError("该资产下接口名称已存在", details={"name": payload.name})

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(interface, payload, required={"name", "status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="topology.interface",
        business_id=str(interface.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新设备接口",
    )
    asset = db.get(Asset, interface.asset_id)
    return _payload(interface, asset.name if asset else None)


def interface_options(db: Session, *, asset_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    stmt = select(TopologyInterface.id, TopologyInterface.name, TopologyInterface.asset_id)
    if asset_id is not None:
        stmt = stmt.where(TopologyInterface.asset_id == asset_id)
    rows = db.execute(stmt.order_by(TopologyInterface.name)).all()
    return [{"id": str(row.id), "name": row.name, "asset_id": str(row.asset_id)} for row in rows]
