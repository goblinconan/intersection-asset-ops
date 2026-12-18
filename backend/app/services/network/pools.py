"""地址池维护：同一网络域内 CIDR 不得重叠。"""

import ipaddress
import uuid
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import IpamAddressPool, IpamNetworkDomain, IpamPrefix
from app.schemas.network_resources import PoolCreate, PoolUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(pool: IpamAddressPool, domain_name: str | None = None, prefix_count: int = 0) -> dict[str, Any]:
    return {
        "id": str(pool.id),
        "network_domain_id": str(pool.network_domain_id),
        "network_domain_name": domain_name,
        "code": pool.code,
        "name": pool.name,
        "cidr": str(pool.cidr),
        "prefix_length": pool.prefix_length,
        "address_family": pool.address_family,
        "status": pool.status,
        "description": pool.description,
        "prefix_count": prefix_count,
        "created_at": iso(pool.created_at),
        "updated_at": iso(pool.updated_at),
    }


def _network(payload: PoolCreate) -> ipaddress.IPv4Network:
    network = ipaddress.ip_network(str(payload.cidr), strict=False)
    if network.version != 4:
        raise ValidationAppError("地址池仅支持 IPv4", details={"cidr": str(payload.cidr)})
    if not 8 <= network.prefixlen <= 30:
        raise ValidationAppError(
            "地址池掩码必须在 /8 至 /30 之间", details={"prefix_length": network.prefixlen}
        )
    return network


def _ensure_no_overlap(
    db: Session,
    *,
    domain_id: uuid.UUID,
    cidr: str,
    status: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    if status == "DISABLED":
        return
    sql = (
        "SELECT id, code FROM ipam.address_pools "
        "WHERE network_domain_id = :domain_id AND status <> 'DISABLED' "
        "AND cidr && CAST(:cidr AS cidr)"
    )
    params: dict[str, Any] = {"domain_id": domain_id, "cidr": cidr}
    if exclude_id is not None:
        sql += " AND id <> :exclude_id"
        params["exclude_id"] = exclude_id
    row = db.execute(text(sql), params).first()
    if row is not None:
        raise ConflictError(
            "地址池与同网络域内已有地址池重叠",
            details={"conflict_pool_id": str(row.id), "conflict_code": row.code, "cidr": cidr},
        )


def list_pools(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    network_domain_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(IpamAddressPool.code.ilike(pattern), IpamAddressPool.name.ilike(pattern)))
    if network_domain_id is not None:
        filters.append(IpamAddressPool.network_domain_id == network_domain_id)
    if status:
        filters.append(IpamAddressPool.status == status)

    total = db.scalar(select(func.count(IpamAddressPool.id)).where(*filters)) or 0
    prefix_count = (
        select(func.count(IpamPrefix.id))
        .where(IpamPrefix.pool_id == IpamAddressPool.id)
        .correlate(IpamAddressPool)
        .scalar_subquery()
    )
    rows = db.execute(
        select(IpamAddressPool, IpamNetworkDomain.name, prefix_count)
        .outerjoin(IpamNetworkDomain, IpamAddressPool.network_domain_id == IpamNetworkDomain.id)
        .where(*filters)
        .order_by(IpamAddressPool.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[_payload(pool, name, int(prefixes or 0)) for pool, name, prefixes in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def get_pool_detail(db: Session, pool_id: uuid.UUID) -> dict[str, Any]:
    pool = db.get(IpamAddressPool, pool_id)
    if pool is None:
        raise NotFoundError("地址池不存在", details={"pool_id": str(pool_id)})
    domain = db.get(IpamNetworkDomain, pool.network_domain_id)
    prefix_count = db.scalar(select(func.count(IpamPrefix.id)).where(IpamPrefix.pool_id == pool.id)) or 0
    return _payload(pool, domain.name if domain else None, int(prefix_count))


def create_pool(db: Session, payload: PoolCreate, *, operator: str | None = None) -> dict[str, Any]:
    ensure_exists(db, IpamNetworkDomain, payload.network_domain_id, "网络域不存在", "network_domain_id")
    network = _network(payload)
    cidr = str(network)
    exists = db.scalar(
        select(IpamAddressPool.id).where(
            IpamAddressPool.network_domain_id == payload.network_domain_id,
            IpamAddressPool.code == payload.code,
        )
    )
    if exists is not None:
        raise ConflictError("该网络域下地址池编码已存在", details={"code": payload.code})
    _ensure_no_overlap(db, domain_id=payload.network_domain_id, cidr=cidr, status=payload.status)

    pool = IpamAddressPool(
        network_domain_id=payload.network_domain_id,
        code=payload.code,
        name=payload.name,
        cidr=cidr,
        prefix_length=network.prefixlen,
        address_family=4,
        status=payload.status,
        description=payload.description,
    )
    db.add(pool)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="ipam.address_pool",
        business_id=str(pool.id),
        new_value={"code": pool.code, "cidr": str(pool.cidr)},
        reason="新建地址池",
    )
    return get_pool_detail(db, pool.id)


def update_pool(
    db: Session, pool_id: uuid.UUID, payload: PoolUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    pool = db.get(IpamAddressPool, pool_id)
    if pool is None:
        raise NotFoundError("地址池不存在", details={"pool_id": str(pool_id)})
    next_status = payload.status if payload.status is not None else pool.status
    if next_status != pool.status or payload.status is not None:
        _ensure_no_overlap(
            db,
            domain_id=pool.network_domain_id,
            cidr=str(pool.cidr),
            status=next_status,
            exclude_id=pool.id,
        )

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(pool, payload, required={"name", "status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="ipam.address_pool",
        business_id=str(pool.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新地址池",
    )
    return get_pool_detail(db, pool.id)


def pool_options(db: Session, *, network_domain_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    stmt = select(IpamAddressPool.id, IpamAddressPool.code, IpamAddressPool.name, IpamAddressPool.cidr)
    if network_domain_id is not None:
        stmt = stmt.where(IpamAddressPool.network_domain_id == network_domain_id)
    rows = db.execute(stmt.order_by(IpamAddressPool.code)).all()
    return [{"id": str(row.id), "code": row.code, "name": row.name, "cidr": str(row.cidr)} for row in rows]
