"""设备查询服务：按路口、类型、状态与关键字检索，附当前 IP 绑定。"""

import uuid
from typing import Any

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import Device, DeviceIp, DeviceType, Intersection, Subnet
from app.schemas.pagination import Page, PageParams
from app.services.catalog.common import iso, like, text


def active_ip_subquery():
    """设备当前生效绑定的 IP；同一设备历史绑定中取最新一条 ACTIVE。"""
    return (
        select(DeviceIp.ip_address)
        .where(DeviceIp.device_id == Device.id, DeviceIp.binding_status == "ACTIVE")
        .order_by(DeviceIp.valid_from.desc())
        .limit(1)
        .correlate(Device)
        .scalar_subquery()
    )


def device_payload(
    device: Device,
    device_type: DeviceType | None,
    *,
    intersection: Intersection | None,
    ip_address: Any = None,
) -> dict[str, Any]:
    return {
        "id": str(device.id),
        "device_code": device.device_code,
        "device_name": device.device_name,
        "status": device.status,
        "manufacturer": device.manufacturer,
        "model": device.model,
        "serial_number": device.serial_number,
        "mac_address": device.mac_address,
        "description": device.description,
        "device_type": (
            {
                "id": str(device_type.id),
                "code": device_type.code,
                "name": device_type.name,
                "category": device_type.category,
            }
            if device_type
            else None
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
        "ip_address": text(ip_address),
        "created_at": iso(device.created_at),
        "updated_at": iso(device.updated_at),
    }


def list_devices(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    intersection_id: uuid.UUID | None = None,
    device_type_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                Device.device_code.ilike(pattern),
                Device.device_name.ilike(pattern),
                cast(Device.serial_number, String).ilike(pattern),
            )
        )
    if intersection_id is not None:
        filters.append(Device.intersection_id == intersection_id)
    if device_type_id is not None:
        filters.append(Device.device_type_id == device_type_id)
    if status:
        filters.append(Device.status == status)

    total = db.scalar(select(func.count(Device.id)).where(*filters)) or 0
    rows = db.execute(
        select(Device, DeviceType, Intersection, active_ip_subquery().label("ip_address"))
        .join(Intersection, Device.intersection_id == Intersection.id)
        .outerjoin(DeviceType, Device.device_type_id == DeviceType.id)
        .where(*filters)
        .order_by(Intersection.code, Device.device_code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        device_payload(device, device_type, intersection=intersection, ip_address=ip_address)
        for device, device_type, intersection, ip_address in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def get_device_detail(db: Session, device_id: uuid.UUID) -> dict[str, Any]:
    row = db.execute(
        select(Device, DeviceType, Intersection, active_ip_subquery().label("ip_address"))
        .join(Intersection, Device.intersection_id == Intersection.id)
        .outerjoin(DeviceType, Device.device_type_id == DeviceType.id)
        .where(Device.id == device_id)
    ).first()
    if row is None:
        raise NotFoundError("设备不存在", details={"device_id": str(device_id)})
    device, device_type, intersection, ip_address = row
    payload = device_payload(device, device_type, intersection=intersection, ip_address=ip_address)

    bindings = db.execute(
        select(DeviceIp, Subnet)
        .join(Subnet, DeviceIp.subnet_id == Subnet.id)
        .where(DeviceIp.device_id == device.id)
        .order_by(DeviceIp.valid_from.desc())
        .limit(100)
    ).all()
    payload["bindings"] = [
        {
            "id": str(binding.id),
            "ip_address": text(binding.ip_address),
            "binding_status": binding.binding_status,
            "subnet": {"id": str(subnet.id), "cidr": str(subnet.cidr), "subnet_code": subnet.subnet_code},
            "valid_from": iso(binding.valid_from),
            "valid_to": iso(binding.valid_to),
            "created_by": binding.created_by,
            "change_reason": binding.change_reason,
        }
        for binding, subnet in bindings
    ]
    return payload
