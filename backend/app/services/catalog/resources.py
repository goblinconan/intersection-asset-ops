"""资源查询服务：地址池、VLAN 与地址段。"""

import ipaddress
import uuid
from typing import Any

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    Device,
    DeviceIp,
    Intersection,
    IntersectionNetwork,
    IpPool,
    IpReservation,
    NetworkDomain,
    Subnet,
    Vlan,
)
from app.schemas.catalog import PoolCreate, PoolUpdate
from app.schemas.pagination import Page, PageParams
from app.services.catalog.common import iso, like, text
from app.services.ipam.audit import record as record_audit


def _pool_capacity(prefix_length: int) -> int:
    return max(2 ** (32 - prefix_length) - 2, 0)


def _utilization(capacity: int, used: int) -> float:
    if capacity <= 0:
        return 0.0
    return round(min(used / capacity, 1.0), 4)


def _pool_payload(
    pool: IpPool,
    domain: NetworkDomain | None,
    *,
    subnet_count: int,
    used_addresses: int,
) -> dict[str, Any]:
    capacity = _pool_capacity(pool.prefix_length)
    return {
        "id": str(pool.id),
        "code": pool.code,
        "name": pool.name,
        "cidr": str(pool.cidr),
        "prefix_length": pool.prefix_length,
        "address_family": pool.address_family,
        "status": pool.status,
        "description": pool.description,
        "network_domain": (
            {"id": str(domain.id), "code": domain.code, "name": domain.name} if domain else None
        ),
        "subnet_count": subnet_count,
        "total_capacity": capacity,
        "used_addresses": used_addresses,
        "remaining_addresses": max(capacity - used_addresses, 0),
        "utilization": _utilization(capacity, used_addresses),
        "created_at": iso(pool.created_at),
        "updated_at": iso(pool.updated_at),
    }


def _pool_metrics(db: Session) -> dict[uuid.UUID, dict[str, int]]:
    """一次聚合所有地址池的已划分子网数与已占用地址数。"""
    subnet_count = func.count(Subnet.id)
    used = func.coalesce(func.sum(Subnet.usable_count), 0)
    rows = db.execute(
        select(Subnet.pool_id, subnet_count, used).where(Subnet.status != "DISABLED").group_by(Subnet.pool_id)
    ).all()
    return {
        pool_id: {"subnet_count": int(count or 0), "used_addresses": int(used_addresses or 0)}
        for pool_id, count, used_addresses in rows
    }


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
        filters.append(
            or_(
                IpPool.code.ilike(pattern),
                IpPool.name.ilike(pattern),
                cast(IpPool.cidr, String).ilike(pattern),
            )
        )
    if network_domain_id is not None:
        filters.append(IpPool.network_domain_id == network_domain_id)
    if status:
        filters.append(IpPool.status == status)

    total = db.scalar(select(func.count(IpPool.id)).where(*filters)) or 0
    rows = db.execute(
        select(IpPool, NetworkDomain)
        .join(NetworkDomain, IpPool.network_domain_id == NetworkDomain.id)
        .where(*filters)
        .order_by(IpPool.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    metrics = _pool_metrics(db)
    items = [
        _pool_payload(
            pool,
            domain,
            subnet_count=metrics.get(pool.id, {}).get("subnet_count", 0),
            used_addresses=metrics.get(pool.id, {}).get("used_addresses", 0),
        )
        for pool, domain in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def pool_usage_overview(db: Session, *, limit: int = 5) -> list[dict[str, Any]]:
    """概览用：按使用率倒序返回地址池占用情况。"""
    rows = db.execute(
        select(IpPool, NetworkDomain)
        .join(NetworkDomain, IpPool.network_domain_id == NetworkDomain.id)
        .order_by(IpPool.code)
    ).all()
    metrics = _pool_metrics(db)
    payloads = [
        _pool_payload(
            pool,
            domain,
            subnet_count=metrics.get(pool.id, {}).get("subnet_count", 0),
            used_addresses=metrics.get(pool.id, {}).get("used_addresses", 0),
        )
        for pool, domain in rows
    ]
    payloads.sort(key=lambda item: item["utilization"], reverse=True)
    return payloads[:limit]


def get_pool_detail(db: Session, pool_id: uuid.UUID) -> dict[str, Any]:
    pool = db.get(IpPool, pool_id)
    if pool is None:
        raise NotFoundError("地址池不存在", details={"pool_id": str(pool_id)})
    domain = db.get(NetworkDomain, pool.network_domain_id)
    metrics = _pool_metrics(db).get(pool.id, {})
    payload = _pool_payload(
        pool,
        domain,
        subnet_count=metrics.get("subnet_count", 0),
        used_addresses=metrics.get("used_addresses", 0),
    )
    subnets = db.execute(
        select(Subnet, Intersection, IntersectionNetwork, Vlan)
        .join(IntersectionNetwork, Subnet.network_id == IntersectionNetwork.id)
        .join(Intersection, IntersectionNetwork.intersection_id == Intersection.id)
        .join(Vlan, IntersectionNetwork.vlan_id == Vlan.id)
        .where(Subnet.pool_id == pool.id)
        .order_by(Intersection.code, Subnet.subnet_sequence)
        .limit(200)
    ).all()
    payload["subnets"] = [
        subnet_payload(
            subnet,
            intersection=intersection,
            network=network,
            vlan=vlan,
            pool=pool,
            domain=domain,
        )
        for subnet, intersection, network, vlan in subnets
    ]
    return payload


def _parse_pool_cidr(cidr: str) -> ipaddress.IPv4Network:
    try:
        network = ipaddress.ip_network(cidr.strip(), strict=True)
    except ValueError as exc:
        raise ValidationAppError("CIDR 需按前缀对齐，如 10.10.0.0/16", details={"cidr": cidr}) from exc
    if network.version != 4:
        raise ValidationAppError("仅支持 IPv4 地址池", details={"cidr": cidr})
    if not 8 <= network.prefixlen <= 30:
        raise ValidationAppError(
            "地址池掩码需在 /8 ~ /30 之间",
            details={"cidr": cidr, "prefix_length": network.prefixlen},
        )
    return network


def create_pool(
    db: Session,
    payload: PoolCreate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    domain = db.get(NetworkDomain, payload.network_domain_id)
    if domain is None:
        raise NotFoundError("网络域不存在", details={"network_domain_id": str(payload.network_domain_id)})
    duplicated = db.scalar(
        select(IpPool.id).where(IpPool.network_domain_id == domain.id, IpPool.code == payload.code)
    )
    if duplicated is not None:
        raise ConflictError("地址池编码已存在", details={"code": payload.code})

    network = _parse_pool_cidr(payload.cidr)
    conflict = db.scalar(
        select(IpPool)
        .where(
            IpPool.network_domain_id == domain.id,
            IpPool.status != "DISABLED",
            sql_text("ip_pools.cidr && CAST(:new_cidr AS cidr)").bindparams(new_cidr=str(network)),
        )
        .limit(1)
    )
    if conflict is not None:
        raise ConflictError(
            f"地址池 {network} 与同网络域内 {conflict.code}（{conflict.cidr}）重叠",
            details={"cidr": str(network), "conflict_pool_id": str(conflict.id)},
        )

    pool = IpPool(
        network_domain_id=domain.id,
        code=payload.code,
        name=payload.name,
        cidr=str(network),
        prefix_length=network.prefixlen,
        status=payload.status,
        description=payload.description,
    )
    db.add(pool)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="pool",
        business_id=str(pool.id),
        new_value={
            "code": pool.code,
            "cidr": str(pool.cidr),
            "prefix_length": pool.prefix_length,
            "network_domain_code": domain.code,
            "status": pool.status,
        },
        reason="新建地址池",
    )
    return get_pool_detail(db, pool.id)


def update_pool(
    db: Session,
    pool_id: uuid.UUID,
    payload: PoolUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    pool = db.get(IpPool, pool_id)
    if pool is None:
        raise NotFoundError("地址池不存在", details={"pool_id": str(pool_id)})
    fields = payload.model_fields_set
    if not fields:
        raise ValidationAppError("未提供任何需要更新的字段")

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    for name in fields:
        value = getattr(payload, name)
        if name in {"name", "status"} and value is None:
            raise ValidationAppError(f"字段 {name} 不能为空", details={"field": name})
        old_value[name] = getattr(pool, name)
        setattr(pool, name, value)
        new_value[name] = value

    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="pool",
        business_id=str(pool.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新地址池信息",
    )
    return get_pool_detail(db, pool.id)


def subnet_payload(
    subnet: Subnet,
    *,
    intersection: Intersection | None = None,
    network: IntersectionNetwork | None = None,
    vlan: Vlan | None = None,
    pool: IpPool | None = None,
    domain: NetworkDomain | None = None,
) -> dict[str, Any]:
    """地址段统一响应结构，列表、详情与路口详情共用。"""
    remaining = max(0, subnet.usable_count - subnet.reserved_count - subnet.allocated_count)
    return {
        "id": str(subnet.id),
        "subnet_code": subnet.subnet_code,
        "cidr": str(subnet.cidr),
        "network_address": str(subnet.network_address),
        "subnet_mask": str(subnet.subnet_mask),
        "prefix_length": subnet.prefix_length,
        "gateway_ip": str(subnet.gateway_ip),
        "broadcast_address": str(subnet.broadcast_address),
        "usable_start": str(subnet.usable_start),
        "usable_end": str(subnet.usable_end),
        "subnet_type": subnet.subnet_type,
        "subnet_sequence": subnet.subnet_sequence,
        "status": subnet.status,
        "total_addresses": subnet.total_addresses,
        "usable_count": subnet.usable_count,
        "allocated_count": subnet.allocated_count,
        "reserved_count": subnet.reserved_count,
        "remaining_capacity": remaining,
        "utilization": _utilization(
            max(subnet.usable_count - subnet.reserved_count, 0), subnet.allocated_count
        ),
        "description": subnet.description,
        "created_by": subnet.created_by,
        "created_at": iso(subnet.created_at),
        "updated_at": iso(subnet.updated_at),
        "intersection": (
            {
                "id": str(intersection.id),
                "code": intersection.code,
                "name": intersection.name,
                "status": intersection.status,
            }
            if intersection
            else None
        ),
        "network": ({"id": str(network.id), "status": network.status} if network is not None else None),
        "network_domain": (
            {"id": str(domain.id), "code": domain.code, "name": domain.name} if domain else None
        ),
        "vlan": (
            {
                "id": str(vlan.id),
                "vlan_id": vlan.vlan_id,
                "vlan_name": vlan.vlan_name,
                "status": vlan.status,
                "locked": vlan.locked,
            }
            if vlan
            else None
        ),
        "pool": ({"id": str(pool.id), "code": pool.code, "cidr": str(pool.cidr)} if pool else None),
    }


_SUBNET_SELECT = (
    select(
        Subnet,
        Intersection,
        IntersectionNetwork,
        Vlan,
        IpPool,
        NetworkDomain,
    )
    .join(IntersectionNetwork, Subnet.network_id == IntersectionNetwork.id)
    .join(Intersection, IntersectionNetwork.intersection_id == Intersection.id)
    .join(Vlan, IntersectionNetwork.vlan_id == Vlan.id)
    .join(IpPool, Subnet.pool_id == IpPool.id)
    .join(NetworkDomain, IntersectionNetwork.network_domain_id == NetworkDomain.id)
)


def list_subnets(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    intersection_id: uuid.UUID | None = None,
    network_domain_id: uuid.UUID | None = None,
    pool_id: uuid.UUID | None = None,
    subnet_type: str | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                cast(Subnet.cidr, String).ilike(pattern),
                Subnet.subnet_code.ilike(pattern),
            )
        )
    if intersection_id is not None:
        filters.append(IntersectionNetwork.intersection_id == intersection_id)
    if network_domain_id is not None:
        filters.append(IntersectionNetwork.network_domain_id == network_domain_id)
    if pool_id is not None:
        filters.append(Subnet.pool_id == pool_id)
    if subnet_type:
        filters.append(Subnet.subnet_type == subnet_type)
    if status:
        filters.append(Subnet.status == status)

    total = (
        db.scalar(
            select(func.count(Subnet.id))
            .join(IntersectionNetwork, Subnet.network_id == IntersectionNetwork.id)
            .where(*filters)
        )
        or 0
    )
    rows = db.execute(
        _SUBNET_SELECT.where(*filters)
        .order_by(Subnet.subnet_code, Subnet.subnet_sequence)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        subnet_payload(
            subnet,
            intersection=intersection,
            network=network,
            vlan=vlan,
            pool=pool,
            domain=domain,
        )
        for subnet, intersection, network, vlan, pool, domain in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def get_subnet_detail(db: Session, subnet_id: uuid.UUID) -> dict[str, Any]:
    row = db.execute(_SUBNET_SELECT.where(Subnet.id == subnet_id)).first()
    if row is None:
        raise NotFoundError("地址段不存在", details={"subnet_id": str(subnet_id)})
    subnet, intersection, network, vlan, pool, domain = row
    payload = subnet_payload(
        subnet,
        intersection=intersection,
        network=network,
        vlan=vlan,
        pool=pool,
        domain=domain,
    )
    reservations = db.scalars(
        select(IpReservation).where(IpReservation.subnet_id == subnet.id).order_by(IpReservation.ip_address)
    ).all()
    payload["reservations"] = [
        {
            "id": str(item.id),
            "ip_address": str(item.ip_address),
            "reason": item.reason,
            "status": item.status,
            "created_by": item.created_by,
            "created_at": iso(item.created_at),
        }
        for item in reservations
    ]

    bindings = db.execute(
        select(DeviceIp, Device)
        .join(Device, DeviceIp.device_id == Device.id)
        .where(DeviceIp.subnet_id == subnet.id)
        .order_by(DeviceIp.valid_from.desc())
        .limit(200)
    ).all()
    payload["device_bindings"] = [
        {
            "id": str(binding.id),
            "device": {
                "id": str(device.id),
                "device_code": device.device_code,
                "device_name": device.device_name,
                "status": device.status,
            },
            "ip_address": text(binding.ip_address),
            "binding_status": binding.binding_status,
            "valid_from": iso(binding.valid_from),
            "valid_to": iso(binding.valid_to),
            "created_by": binding.created_by,
            "change_reason": binding.change_reason,
        }
        for binding, device in bindings
    ]
    return payload


def list_vlans(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    network_domain_id: uuid.UUID | None = None,
    status: str | None = None,
    locked: bool | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                Vlan.vlan_name.ilike(pattern),
                cast(Vlan.vlan_id, String).ilike(pattern),
            )
        )
    if network_domain_id is not None:
        filters.append(Vlan.network_domain_id == network_domain_id)
    if status:
        filters.append(Vlan.status == status)
    if locked is not None:
        filters.append(Vlan.locked.is_(locked))

    total = db.scalar(select(func.count(Vlan.id)).where(*filters)) or 0
    vlans = db.scalars(
        select(Vlan).where(*filters).order_by(Vlan.vlan_id).offset(params.offset).limit(params.limit)
    ).all()
    vlan_ids = [item.id for item in vlans]
    networks = (
        db.scalars(select(IntersectionNetwork).where(IntersectionNetwork.vlan_id.in_(vlan_ids))).all()
        if vlan_ids
        else []
    )
    network_by_vlan = {}
    for network in networks:
        network_by_vlan.setdefault(network.vlan_id, network)
    intersection_ids = {network.intersection_id for network in networks}
    intersections = (
        db.scalars(select(Intersection).where(Intersection.id.in_(intersection_ids))).all()
        if intersection_ids
        else []
    )
    intersection_by_id = {item.id: item for item in intersections}
    domain_ids = {item.network_domain_id for item in vlans}
    domains = (
        db.scalars(select(NetworkDomain).where(NetworkDomain.id.in_(domain_ids))).all() if domain_ids else []
    )
    domain_by_id = {item.id: item for item in domains}
    subnet_counts = {}
    if vlan_ids:
        rows = db.execute(
            select(IntersectionNetwork.vlan_id, func.count(Subnet.id))
            .join(Subnet, Subnet.network_id == IntersectionNetwork.id)
            .where(IntersectionNetwork.vlan_id.in_(vlan_ids), Subnet.status != "DISABLED")
            .group_by(IntersectionNetwork.vlan_id)
        ).all()
        subnet_counts = {vlan_id: int(count) for vlan_id, count in rows}

    items = []
    for vlan in vlans:
        network = network_by_vlan.get(vlan.id)
        intersection = intersection_by_id.get(network.intersection_id) if network else None
        domain = domain_by_id.get(vlan.network_domain_id)
        items.append(
            {
                "id": str(vlan.id),
                "vlan_id": vlan.vlan_id,
                "vlan_name": vlan.vlan_name,
                "status": vlan.status,
                "locked": vlan.locked,
                "description": vlan.description,
                "network_domain": (
                    {"id": str(domain.id), "code": domain.code, "name": domain.name} if domain else None
                ),
                "intersection": (
                    {
                        "id": str(intersection.id),
                        "code": intersection.code,
                        "name": intersection.name,
                    }
                    if intersection
                    else None
                ),
                "network_status": network.status if network else None,
                "subnet_count": subnet_counts.get(vlan.id, 0),
                "created_at": iso(vlan.created_at),
                "updated_at": iso(vlan.updated_at),
            }
        )
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)
