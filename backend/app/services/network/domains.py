"""网络域维护。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import IpamAddressPool, IpamNetworkDomain, IpamPrefix, IpamVlan
from app.schemas.network_resources import DomainCreate, DomainUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(domain: IpamNetworkDomain, pool_count: int = 0, vlan_count: int = 0) -> dict[str, Any]:
    return {
        "id": str(domain.id),
        "code": domain.code,
        "name": domain.name,
        "status": domain.status,
        "description": domain.description,
        "pool_count": pool_count,
        "vlan_count": vlan_count,
        "created_at": iso(domain.created_at),
        "updated_at": iso(domain.updated_at),
    }


def list_domains(
    db: Session, *, params: PageParams, keyword: str | None = None, status: str | None = None
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(IpamNetworkDomain.code.ilike(pattern), IpamNetworkDomain.name.ilike(pattern)))
    if status:
        filters.append(IpamNetworkDomain.status == status)

    total = db.scalar(select(func.count(IpamNetworkDomain.id)).where(*filters)) or 0
    pool_count = (
        select(func.count(IpamAddressPool.id))
        .where(IpamAddressPool.network_domain_id == IpamNetworkDomain.id)
        .correlate(IpamNetworkDomain)
        .scalar_subquery()
    )
    vlan_count = (
        select(func.count(IpamVlan.id))
        .where(IpamVlan.network_domain_id == IpamNetworkDomain.id)
        .correlate(IpamNetworkDomain)
        .scalar_subquery()
    )
    rows = db.execute(
        select(IpamNetworkDomain, pool_count, vlan_count)
        .where(*filters)
        .order_by(IpamNetworkDomain.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[_payload(domain, int(pools or 0), int(vlans or 0)) for domain, pools, vlans in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def create_domain(db: Session, payload: DomainCreate, *, operator: str | None = None) -> dict[str, Any]:
    if db.scalar(select(IpamNetworkDomain.id).where(IpamNetworkDomain.code == payload.code)):
        raise ConflictError("网络域编码已存在", details={"code": payload.code})
    domain = IpamNetworkDomain(**payload.model_dump())
    db.add(domain)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="ipam.network_domain",
        business_id=str(domain.id),
        new_value={"code": domain.code, "name": domain.name},
        reason="新建网络域",
    )
    return _payload(domain)


def update_domain(
    db: Session, domain_id: uuid.UUID, payload: DomainUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    domain = db.get(IpamNetworkDomain, domain_id)
    if domain is None:
        raise NotFoundError("网络域不存在", details={"domain_id": str(domain_id)})
    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(domain, payload, required={"name", "status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="ipam.network_domain",
        business_id=str(domain.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新网络域",
    )
    return _payload(domain)


def domain_options(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(
        select(IpamNetworkDomain.id, IpamNetworkDomain.code, IpamNetworkDomain.name)
        .where(IpamNetworkDomain.status == "ACTIVE")
        .order_by(IpamNetworkDomain.code)
    ).all()
    return [{"id": str(row.id), "code": row.code, "name": row.name} for row in rows]


def network_summary(db: Session) -> dict[str, Any]:
    """网络资源总览：网络域、地址池、VLAN、网段与 IP 数量。"""
    from app.models import IpamIpAddress

    return {
        "domains": int(db.scalar(select(func.count(IpamNetworkDomain.id))) or 0),
        "pools": int(db.scalar(select(func.count(IpamAddressPool.id))) or 0),
        "vlans": int(db.scalar(select(func.count(IpamVlan.id))) or 0),
        "prefixes": int(db.scalar(select(func.count(IpamPrefix.id))) or 0),
        "addresses": int(db.scalar(select(func.count(IpamIpAddress.id))) or 0),
    }
