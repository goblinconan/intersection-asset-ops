"""网段维护：Primary/Sub 网段、容量统计与重叠检测。"""

import ipaddress
import uuid
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    IpamAddressPool,
    IpamIpAddress,
    IpamNetworkDomain,
    IpamPrefix,
    IpamVlan,
    Site,
)
from app.schemas.network_resources import PrefixCreate, PrefixUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _validate_gateway(gateway: Any, network: ipaddress.IPv4Network) -> None:
    if gateway is None:
        return
    ip = ipaddress.ip_address(str(gateway))
    if ip not in network:
        raise ValidationAppError(
            "网关地址必须位于网段内", details={"gateway": str(ip), "prefix": str(network)}
        )
    if ip in (network.network_address, network.broadcast_address):
        raise ValidationAppError("网关不能使用网络地址或广播地址", details={"gateway": str(ip)})


def _network(prefix: Any, prefix_length: int | None = None) -> ipaddress.IPv4Network:
    network = ipaddress.ip_network(str(prefix), strict=False)
    if network.version != 4:
        raise ValidationAppError("网段仅支持 IPv4", details={"prefix": str(prefix)})
    if prefix_length is not None and network.prefixlen != prefix_length:
        raise ValidationAppError("网段与掩码长度不一致", details={"prefix_length": prefix_length})
    if not 8 <= network.prefixlen <= 30:
        raise ValidationAppError(
            "网段掩码必须在 /8 至 /30 之间", details={"prefix_length": network.prefixlen}
        )
    return network


def _capacity(network: ipaddress.IPv4Network, counts: dict[str, int]) -> dict[str, Any]:
    usable = max(network.num_addresses - 2, 0)
    assigned = counts.get("ASSIGNED", 0)
    reserved = counts.get("RESERVED", 0)
    return {
        "usable": usable,
        "assigned": assigned,
        "reserved": reserved,
        "available": max(usable - assigned - reserved, 0),
        "usage_percent": round((assigned + reserved) / usable * 100, 1) if usable else 0.0,
    }


def _status_counts(db: Session, prefix_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(IpamIpAddress.status, func.count(IpamIpAddress.id))
        .where(IpamIpAddress.prefix_id == prefix_id)
        .group_by(IpamIpAddress.status)
    ).all()
    return {status: int(count) for status, count in rows}


def _payload(
    prefix: IpamPrefix,
    *,
    pool_code: str | None = None,
    site_name: str | None = None,
    vlan_tag: int | None = None,
    counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    network = ipaddress.ip_network(str(prefix.prefix), strict=False)
    payload = {
        "id": str(prefix.id),
        "code": prefix.code,
        "pool_id": str(prefix.pool_id),
        "pool_code": pool_code,
        "vlan_id": str(prefix.vlan_id) if prefix.vlan_id else None,
        "vlan_tag": vlan_tag,
        "site_id": str(prefix.site_id) if prefix.site_id else None,
        "site_name": site_name,
        "parent_id": str(prefix.parent_id) if prefix.parent_id else None,
        "prefix": str(prefix.prefix),
        "prefix_length": prefix.prefix_length,
        "role": prefix.role,
        "sequence": prefix.sequence,
        "gateway": str(prefix.gateway) if prefix.gateway else None,
        "status": prefix.status,
        "description": prefix.description,
        "capacity": _capacity(network, counts or {}),
        "created_at": iso(prefix.created_at),
        "updated_at": iso(prefix.updated_at),
    }
    return payload


def _ensure_no_overlap(
    db: Session,
    *,
    cidr: str,
    status: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    if status == "DISABLED":
        return
    sql = "SELECT id, code FROM ipam.prefixes WHERE status <> 'DISABLED' AND prefix && CAST(:cidr AS cidr)"
    params: dict[str, Any] = {"cidr": cidr}
    if exclude_id is not None:
        sql += " AND id <> :exclude_id"
        params["exclude_id"] = exclude_id
    row = db.execute(text(sql), params).first()
    if row is not None:
        raise ConflictError(
            "网段与已有网段重叠",
            details={"conflict_prefix_id": str(row.id), "conflict_code": row.code, "prefix": cidr},
        )


def _validate_refs(
    db: Session,
    *,
    pool_id: uuid.UUID,
    vlan_id: uuid.UUID | None,
    site_id: uuid.UUID | None,
    parent_id: uuid.UUID | None,
    network: ipaddress.IPv4Network,
) -> None:
    pool = db.get(IpamAddressPool, pool_id)
    if pool is None:
        raise NotFoundError("地址池不存在", details={"pool_id": str(pool_id)})
    pool_network = ipaddress.ip_network(str(pool.cidr), strict=False)
    if not network.subnet_of(pool_network):
        raise ValidationAppError(
            "网段必须位于所属地址池内",
            details={"prefix": str(network), "pool": str(pool.cidr)},
        )
    if vlan_id is not None:
        vlan = db.get(IpamVlan, vlan_id)
        if vlan is None:
            raise NotFoundError("VLAN 不存在", details={"vlan_id": str(vlan_id)})
        if vlan.network_domain_id != pool.network_domain_id:
            raise ValidationAppError(
                "VLAN 与地址池不属于同一网络域",
                details={"vlan_domain_id": str(vlan.network_domain_id)},
            )
    if site_id is not None:
        ensure_exists(db, Site, site_id, "路口不存在", "site_id")
    if parent_id is not None:
        parent = db.get(IpamPrefix, parent_id)
        if parent is None:
            raise NotFoundError("上级网段不存在", details={"parent_id": str(parent_id)})
        parent_network = ipaddress.ip_network(str(parent.prefix), strict=False)
        if not network.subnet_of(parent_network):
            raise ValidationAppError(
                "子网段必须位于上级网段内",
                details={"prefix": str(network), "parent": str(parent.prefix)},
            )


def list_prefixes(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    pool_id: uuid.UUID | None = None,
    site_id: uuid.UUID | None = None,
    vlan_id: uuid.UUID | None = None,
    role: str | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(IpamPrefix.code.ilike(pattern), cast_to_text(IpamPrefix.prefix).ilike(pattern)))
    if pool_id is not None:
        filters.append(IpamPrefix.pool_id == pool_id)
    if site_id is not None:
        filters.append(IpamPrefix.site_id == site_id)
    if vlan_id is not None:
        filters.append(IpamPrefix.vlan_id == vlan_id)
    if role:
        filters.append(IpamPrefix.role == role)
    if status:
        filters.append(IpamPrefix.status == status)

    total = db.scalar(select(func.count(IpamPrefix.id)).where(*filters)) or 0
    rows = db.execute(
        select(
            IpamPrefix,
            IpamAddressPool.code,
            Site.name,
            IpamVlan.vlan_id,
        )
        .outerjoin(IpamAddressPool, IpamPrefix.pool_id == IpamAddressPool.id)
        .outerjoin(Site, IpamPrefix.site_id == Site.id)
        .outerjoin(IpamVlan, IpamPrefix.vlan_id == IpamVlan.id)
        .where(*filters)
        .order_by(IpamPrefix.prefix)
        .offset(params.offset)
        .limit(params.limit)
    ).all()

    items = []
    for prefix, pool_code, site_name, vlan_tag in rows:
        items.append(
            _payload(
                prefix,
                pool_code=pool_code,
                site_name=site_name,
                vlan_tag=vlan_tag,
                counts=_status_counts(db, prefix.id),
            )
        )
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def cast_to_text(column: Any) -> Any:
    """把 CIDR 列转文本以便模糊搜索。"""
    return func.host(column)


def get_prefix_detail(db: Session, prefix_id: uuid.UUID) -> dict[str, Any]:
    prefix = db.get(IpamPrefix, prefix_id)
    if prefix is None:
        raise NotFoundError("网段不存在", details={"prefix_id": str(prefix_id)})
    pool = db.get(IpamAddressPool, prefix.pool_id)
    site = db.get(Site, prefix.site_id) if prefix.site_id else None
    vlan = db.get(IpamVlan, prefix.vlan_id) if prefix.vlan_id else None
    return _payload(
        prefix,
        pool_code=pool.code if pool else None,
        site_name=site.name if site else None,
        vlan_tag=vlan.vlan_id if vlan else None,
        counts=_status_counts(db, prefix.id),
    )


def create_prefix(db: Session, payload: PrefixCreate, *, operator: str | None = None) -> dict[str, Any]:
    network = _network(payload.prefix)
    _validate_gateway(payload.gateway, network)
    _validate_refs(
        db,
        pool_id=payload.pool_id,
        vlan_id=payload.vlan_id,
        site_id=payload.site_id,
        parent_id=payload.parent_id,
        network=network,
    )
    if payload.code:
        exists = db.scalar(select(IpamPrefix.id).where(IpamPrefix.code == payload.code))
        if exists is not None:
            raise ConflictError("网段编码已存在", details={"code": payload.code})
    duplicate_filters = [
        IpamPrefix.pool_id == payload.pool_id,
        IpamPrefix.role == payload.role,
        IpamPrefix.sequence == payload.sequence,
    ]
    if payload.site_id is None:
        duplicate_filters.append(IpamPrefix.site_id.is_(None))
    else:
        duplicate_filters.append(IpamPrefix.site_id == payload.site_id)
    duplicate = db.scalar(select(IpamPrefix.id).where(*duplicate_filters))
    if duplicate is not None:
        raise ConflictError(
            "该地址池下同角色序号已存在",
            details={"pool_id": str(payload.pool_id), "role": payload.role, "sequence": payload.sequence},
        )
    _ensure_no_overlap(db, cidr=str(network), status=payload.status)

    prefix = IpamPrefix(
        code=payload.code,
        pool_id=payload.pool_id,
        vlan_id=payload.vlan_id,
        site_id=payload.site_id,
        parent_id=payload.parent_id,
        prefix=str(network),
        prefix_length=network.prefixlen,
        role=payload.role,
        sequence=payload.sequence,
        gateway=str(payload.gateway) if payload.gateway else None,
        status=payload.status,
        description=payload.description,
    )
    db.add(prefix)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="ipam.prefix",
        business_id=str(prefix.id),
        new_value={"prefix": str(prefix.prefix), "role": prefix.role},
        reason="新建网段",
    )
    return get_prefix_detail(db, prefix.id)


def update_prefix(
    db: Session, prefix_id: uuid.UUID, payload: PrefixUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    prefix = db.get(IpamPrefix, prefix_id)
    if prefix is None:
        raise NotFoundError("网段不存在", details={"prefix_id": str(prefix_id)})
    network = _network(prefix.prefix, prefix.prefix_length)
    fields = payload.model_fields_set
    if "gateway" in fields:
        _validate_gateway(payload.gateway, network)
    _validate_refs(
        db,
        pool_id=prefix.pool_id,
        vlan_id=payload.vlan_id if "vlan_id" in fields else prefix.vlan_id,
        site_id=payload.site_id if "site_id" in fields else prefix.site_id,
        parent_id=payload.parent_id if "parent_id" in fields else prefix.parent_id,
        network=network,
    )
    if payload.code and payload.code != prefix.code:
        exists = db.scalar(
            select(IpamPrefix.id).where(IpamPrefix.code == payload.code, IpamPrefix.id != prefix.id)
        )
        if exists is not None:
            raise ConflictError("网段编码已存在", details={"code": payload.code})
    next_status = payload.status if payload.status is not None else prefix.status
    _ensure_no_overlap(db, cidr=str(prefix.prefix), status=next_status, exclude_id=prefix.id)

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(prefix, payload, required={"status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="ipam.prefix",
        business_id=str(prefix.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新网段",
    )
    return get_prefix_detail(db, prefix.id)


def prefix_options(
    db: Session, *, pool_id: uuid.UUID | None = None, site_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    stmt = select(IpamPrefix.id, IpamPrefix.code, IpamPrefix.prefix, IpamPrefix.role)
    if pool_id is not None:
        stmt = stmt.where(IpamPrefix.pool_id == pool_id)
    if site_id is not None:
        stmt = stmt.where(IpamPrefix.site_id == site_id)
    rows = db.execute(stmt.order_by(IpamPrefix.prefix)).all()
    return [
        {"id": str(row.id), "code": row.code, "prefix": str(row.prefix), "role": row.role} for row in rows
    ]


def prefix_summary(db: Session) -> dict[str, Any]:
    """网段容量总览：按状态与角色统计。"""
    status_rows = db.execute(
        select(IpamPrefix.status, func.count(IpamPrefix.id)).group_by(IpamPrefix.status)
    ).all()
    role_rows = db.execute(select(IpamPrefix.role, func.count(IpamPrefix.id)).group_by(IpamPrefix.role)).all()
    address_rows = db.execute(
        select(IpamIpAddress.status, func.count(IpamIpAddress.id)).group_by(IpamIpAddress.status)
    ).all()
    domain_total = db.scalar(select(func.count(IpamNetworkDomain.id))) or 0
    return {
        "domains": int(domain_total),
        "by_prefix_status": {status: int(count) for status, count in status_rows},
        "by_role": {role: int(count) for role, count in role_rows},
        "by_address_status": {status: int(count) for status, count in address_rows},
    }
