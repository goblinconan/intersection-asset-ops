"""路口查询与基础维护：列表、详情、新建与信息更新。"""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    Device,
    DeviceType,
    Intersection,
    IntersectionNetwork,
    IpPool,
    NetworkDomain,
    Region,
    Subnet,
    Vlan,
)
from app.schemas.catalog import IntersectionCreate, IntersectionUpdate
from app.schemas.pagination import Page, PageParams
from app.services.catalog.common import iso, like
from app.services.catalog.devices import active_ip_subquery, device_payload
from app.services.catalog.resources import subnet_payload
from app.services.ipam.audit import record as record_audit


def _region_payload(region: Region | None) -> dict[str, Any] | None:
    if region is None:
        return None
    return {
        "id": str(region.id),
        "code": region.code,
        "name": region.name,
        "level": region.level,
    }


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def list_intersections(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    region_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(Intersection.code.ilike(pattern), Intersection.name.ilike(pattern)))
    if region_id is not None:
        filters.append(Intersection.region_id == region_id)
    if status:
        filters.append(Intersection.status == status)

    total = db.scalar(select(func.count(Intersection.id)).where(*filters)) or 0

    network_count = (
        select(func.count(IntersectionNetwork.id))
        .where(IntersectionNetwork.intersection_id == Intersection.id)
        .correlate(Intersection)
        .scalar_subquery()
    )
    subnet_count = (
        select(func.count(Subnet.id))
        .join(IntersectionNetwork, Subnet.network_id == IntersectionNetwork.id)
        .where(IntersectionNetwork.intersection_id == Intersection.id)
        .correlate(Intersection)
        .scalar_subquery()
    )
    device_count = (
        select(func.count(Device.id))
        .where(Device.intersection_id == Intersection.id)
        .correlate(Intersection)
        .scalar_subquery()
    )

    rows = db.execute(
        select(
            Intersection,
            Region,
            network_count.label("network_count"),
            subnet_count.label("subnet_count"),
            device_count.label("device_count"),
        )
        .outerjoin(Region, Intersection.region_id == Region.id)
        .where(*filters)
        .order_by(Intersection.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        {
            "id": str(intersection.id),
            "code": intersection.code,
            "name": intersection.name,
            "status": intersection.status,
            "longitude": _json_value(intersection.longitude),
            "latitude": _json_value(intersection.latitude),
            "description": intersection.description,
            "region": _region_payload(region),
            "network_count": int(networks or 0),
            "subnet_count": int(subnets or 0),
            "device_count": int(devices or 0),
            "created_at": iso(intersection.created_at),
            "updated_at": iso(intersection.updated_at),
        }
        for intersection, region, networks, subnets, devices in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def get_intersection_detail(db: Session, intersection_id: uuid.UUID) -> dict[str, Any]:
    intersection = db.get(Intersection, intersection_id)
    if intersection is None:
        raise NotFoundError("路口不存在", details={"intersection_id": str(intersection_id)})
    region = db.get(Region, intersection.region_id) if intersection.region_id else None

    network_rows = db.execute(
        select(IntersectionNetwork, Vlan, NetworkDomain)
        .join(Vlan, IntersectionNetwork.vlan_id == Vlan.id)
        .join(NetworkDomain, IntersectionNetwork.network_domain_id == NetworkDomain.id)
        .where(IntersectionNetwork.intersection_id == intersection.id)
        .order_by(NetworkDomain.code)
    ).all()

    networks = []
    for network, vlan, domain in network_rows:
        subnet_rows = db.execute(
            select(Subnet, IpPool)
            .join(IpPool, Subnet.pool_id == IpPool.id)
            .where(Subnet.network_id == network.id)
            .order_by(Subnet.subnet_sequence)
        ).all()
        networks.append(
            {
                "id": str(network.id),
                "status": network.status,
                "description": network.description,
                "network_domain": {"id": str(domain.id), "code": domain.code, "name": domain.name},
                "vlan": {
                    "id": str(vlan.id),
                    "vlan_id": vlan.vlan_id,
                    "vlan_name": vlan.vlan_name,
                    "status": vlan.status,
                    "locked": vlan.locked,
                },
                "subnets": [
                    subnet_payload(
                        subnet,
                        intersection=intersection,
                        network=network,
                        vlan=vlan,
                        pool=pool,
                        domain=domain,
                    )
                    for subnet, pool in subnet_rows
                ],
            }
        )

    device_rows = db.execute(
        select(Device, DeviceType, active_ip_subquery().label("ip_address"))
        .outerjoin(DeviceType, Device.device_type_id == DeviceType.id)
        .where(Device.intersection_id == intersection.id)
        .order_by(Device.device_code)
        .limit(200)
    ).all()
    devices = [
        device_payload(device, device_type, intersection=intersection, ip_address=ip_address)
        for device, device_type, ip_address in device_rows
    ]

    status_rows = db.execute(
        select(Device.status, func.count(Device.id))
        .where(Device.intersection_id == intersection.id)
        .group_by(Device.status)
    ).all()

    return {
        "id": str(intersection.id),
        "code": intersection.code,
        "name": intersection.name,
        "status": intersection.status,
        "longitude": _json_value(intersection.longitude),
        "latitude": _json_value(intersection.latitude),
        "description": intersection.description,
        "region": _region_payload(region),
        "networks": networks,
        "devices": devices,
        "device_summary": {
            "total": len(devices),
            "by_status": {status: int(count) for status, count in status_rows},
        },
        "created_at": iso(intersection.created_at),
        "updated_at": iso(intersection.updated_at),
    }


def _ensure_region(db: Session, region_id: uuid.UUID) -> None:
    if db.get(Region, region_id) is None:
        raise NotFoundError("所属区域不存在", details={"region_id": str(region_id)})


def create_intersection(
    db: Session,
    payload: IntersectionCreate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    if db.scalar(select(Intersection.id).where(Intersection.code == payload.code)) is not None:
        raise ConflictError("路口编码已存在", details={"code": payload.code})
    if payload.region_id is not None:
        _ensure_region(db, payload.region_id)

    intersection = Intersection(
        code=payload.code,
        name=payload.name,
        region_id=payload.region_id,
        longitude=payload.longitude,
        latitude=payload.latitude,
        status=payload.status,
        description=payload.description,
    )
    db.add(intersection)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="intersection",
        business_id=str(intersection.id),
        new_value={
            "code": intersection.code,
            "name": intersection.name,
            "status": intersection.status,
            "region_id": str(intersection.region_id) if intersection.region_id else None,
        },
        reason="新建路口",
    )
    return get_intersection_detail(db, intersection.id)


def update_intersection(
    db: Session,
    intersection_id: uuid.UUID,
    payload: IntersectionUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    intersection = db.get(Intersection, intersection_id)
    if intersection is None:
        raise NotFoundError("路口不存在", details={"intersection_id": str(intersection_id)})

    fields = payload.model_fields_set
    if not fields:
        raise ValidationAppError("未提供任何需要更新的字段")

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    for name in fields:
        value = getattr(payload, name)
        if name in {"name", "status"} and value is None:
            raise ValidationAppError(f"字段 {name} 不能为空", details={"field": name})
        if name == "region_id" and value is not None:
            _ensure_region(db, value)
        old_value[name] = _json_value(getattr(intersection, name))
        setattr(intersection, name, value)
        new_value[name] = _json_value(value)

    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="intersection",
        business_id=str(intersection.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新路口基础信息",
    )
    return get_intersection_detail(db, intersection.id)
