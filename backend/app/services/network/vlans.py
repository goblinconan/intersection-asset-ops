"""VLAN 维护：同一网络域内 VLAN ID 唯一，不同网络域可复用。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import IpamNetworkDomain, IpamPrefix, IpamVlan
from app.schemas.network_resources import VlanCreate, VlanUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(vlan: IpamVlan, domain_name: str | None = None, prefix_count: int = 0) -> dict[str, Any]:
    return {
        "id": str(vlan.id),
        "network_domain_id": str(vlan.network_domain_id),
        "network_domain_name": domain_name,
        "vlan_id": vlan.vlan_id,
        "name": vlan.name,
        "status": vlan.status,
        "locked": vlan.locked,
        "description": vlan.description,
        "prefix_count": prefix_count,
        "created_at": iso(vlan.created_at),
        "updated_at": iso(vlan.updated_at),
    }


def list_vlans(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    network_domain_id: uuid.UUID | None = None,
    status: str | None = None,
    vlan_id: int | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(IpamVlan.name.ilike(pattern), IpamVlan.description.ilike(pattern)))
    if network_domain_id is not None:
        filters.append(IpamVlan.network_domain_id == network_domain_id)
    if status:
        filters.append(IpamVlan.status == status)
    if vlan_id is not None:
        filters.append(IpamVlan.vlan_id == vlan_id)

    total = db.scalar(select(func.count(IpamVlan.id)).where(*filters)) or 0
    prefix_count = (
        select(func.count(IpamPrefix.id))
        .where(IpamPrefix.vlan_id == IpamVlan.id)
        .correlate(IpamVlan)
        .scalar_subquery()
    )
    rows = db.execute(
        select(IpamVlan, IpamNetworkDomain.name, prefix_count)
        .outerjoin(IpamNetworkDomain, IpamVlan.network_domain_id == IpamNetworkDomain.id)
        .where(*filters)
        .order_by(IpamVlan.vlan_id)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[_payload(vlan, name, int(prefixes or 0)) for vlan, name, prefixes in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def create_vlan(db: Session, payload: VlanCreate, *, operator: str | None = None) -> dict[str, Any]:
    ensure_exists(db, IpamNetworkDomain, payload.network_domain_id, "网络域不存在", "network_domain_id")
    exists = db.scalar(
        select(IpamVlan.id).where(
            IpamVlan.network_domain_id == payload.network_domain_id,
            IpamVlan.vlan_id == payload.vlan_id,
        )
    )
    if exists is not None:
        raise ConflictError(
            "该网络域内 VLAN ID 已存在",
            details={"network_domain_id": str(payload.network_domain_id), "vlan_id": payload.vlan_id},
        )
    vlan = IpamVlan(**payload.model_dump())
    db.add(vlan)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="ipam.vlan",
        business_id=str(vlan.id),
        new_value={"vlan_id": vlan.vlan_id, "name": vlan.name},
        reason="新建 VLAN",
    )
    domain = db.get(IpamNetworkDomain, vlan.network_domain_id)
    return _payload(vlan, domain.name if domain else None)


def update_vlan(
    db: Session, vlan_id: uuid.UUID, payload: VlanUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    vlan = db.get(IpamVlan, vlan_id)
    if vlan is None:
        raise NotFoundError("VLAN 不存在", details={"vlan_id": str(vlan_id)})
    if vlan.locked and payload.status is not None and payload.status != vlan.status:
        raise ConflictError("VLAN 已锁定，不能变更状态", details={"vlan_id": str(vlan_id)})

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(vlan, payload, required={"name", "status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="ipam.vlan",
        business_id=str(vlan.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新 VLAN",
    )
    domain = db.get(IpamNetworkDomain, vlan.network_domain_id)
    return _payload(vlan, domain.name if domain else None)


def vlan_options(db: Session, *, network_domain_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    stmt = select(IpamVlan.id, IpamVlan.vlan_id, IpamVlan.name, IpamVlan.network_domain_id)
    if network_domain_id is not None:
        stmt = stmt.where(IpamVlan.network_domain_id == network_domain_id)
    rows = db.execute(stmt.order_by(IpamVlan.vlan_id)).all()
    return [
        {
            "id": str(row.id),
            "vlan_id": row.vlan_id,
            "name": row.name,
            "network_domain_id": str(row.network_domain_id),
        }
        for row in rows
    ]
