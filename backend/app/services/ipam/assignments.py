"""设备 IP 分配服务：绑定、换址与释放。

约定：
- 同一 IP 在同一时段只允许一条有效绑定，数据库 GiST 排他约束兜底；
- 换址不删除旧绑定，而是结束其有效期，保留完整历史；
- 地址段已分配计数在同一事务内维护，保证容量统计不漂移。
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import Device, DeviceIp, IntersectionNetwork, IpReservation, Subnet
from app.services.catalog.common import iso, text
from app.services.ipam.audit import record as record_audit
from app.services.ipam.errors import IpamConflict
from app.services.ipam.subnet import validate_assignable


def _now() -> datetime:
    return datetime.now(UTC)


def _reserved_addresses(db: Session, subnet_id: uuid.UUID) -> set[str]:
    rows = db.scalars(
        select(IpReservation.ip_address).where(
            IpReservation.subnet_id == subnet_id, IpReservation.status == "RESERVED"
        )
    ).all()
    return {str(row) for row in rows}


def binding_payload(
    binding: DeviceIp,
    subnet: Subnet | None = None,
    device: Device | None = None,
) -> dict[str, Any]:
    """绑定记录的对外结构，设备详情与地址段详情共用。"""
    payload: dict[str, Any] = {
        "id": str(binding.id),
        "ip_address": text(binding.ip_address),
        "binding_status": binding.binding_status,
        "valid_from": iso(binding.valid_from),
        "valid_to": iso(binding.valid_to),
        "created_by": binding.created_by,
        "change_reason": binding.change_reason,
    }
    if subnet is not None:
        payload["subnet"] = {
            "id": str(subnet.id),
            "cidr": str(subnet.cidr),
            "subnet_code": subnet.subnet_code,
        }
    if device is not None:
        payload["device"] = {
            "id": str(device.id),
            "device_code": device.device_code,
            "device_name": device.device_name,
            "status": device.status,
        }
    return payload


def bind_device_ip(
    db: Session,
    device_id: uuid.UUID,
    *,
    subnet_id: uuid.UUID,
    ip_address: str,
    reason: str,
    operator: str | None = None,
) -> dict[str, Any]:
    """为设备绑定 IP；已有生效绑定时先释放旧绑定，再写入新绑定。"""
    device = db.get(Device, device_id)
    if device is None:
        raise NotFoundError("设备不存在", details={"device_id": str(device_id)})
    subnet = db.scalar(select(Subnet).where(Subnet.id == subnet_id).with_for_update())
    if subnet is None:
        raise NotFoundError("地址段不存在", details={"subnet_id": str(subnet_id)})
    if subnet.status == "DISABLED":
        raise IpamConflict("停用的地址段不能分配设备地址", details={"subnet_id": str(subnet.id)})
    network = db.get(IntersectionNetwork, subnet.network_id)
    if network is None or network.intersection_id != device.intersection_id:
        raise IpamConflict(
            "地址段不属于设备所在路口",
            details={
                "subnet_id": str(subnet.id),
                "device_id": str(device.id),
                "intersection_id": str(device.intersection_id),
            },
        )

    normalized = validate_assignable(subnet, ip_address, reserved_ips=_reserved_addresses(db, subnet.id))
    holder = db.scalar(
        select(DeviceIp).where(
            DeviceIp.subnet_id == subnet.id,
            DeviceIp.ip_address == normalized,
            DeviceIp.binding_status == "ACTIVE",
        )
    )
    if holder is not None:
        raise IpamConflict(
            f"IP {normalized} 已被其他设备占用",
            details={"ip": normalized, "binding_id": str(holder.id), "device_id": str(holder.device_id)},
        )

    now = _now()
    active = db.scalars(
        select(DeviceIp).where(DeviceIp.device_id == device.id, DeviceIp.binding_status == "ACTIVE")
    ).all()
    released: list[dict[str, Any]] = []
    for previous in active:
        if text(previous.ip_address) == normalized:
            raise IpamConflict(
                f"设备当前已绑定 IP {normalized}",
                details={"ip": normalized, "binding_id": str(previous.id)},
            )
        previous_subnet = db.get(Subnet, previous.subnet_id)
        previous.binding_status = "RELEASED"
        previous.valid_to = now
        if previous_subnet is not None:
            previous_subnet.allocated_count = max(0, previous_subnet.allocated_count - 1)
        released.append({"id": str(previous.id), "ip_address": text(previous.ip_address)})

    binding = DeviceIp(
        device_id=device.id,
        subnet_id=subnet.id,
        ip_address=normalized,
        binding_status="ACTIVE",
        valid_from=now,
        created_by=operator,
        change_reason=reason,
    )
    db.add(binding)
    subnet.allocated_count = subnet.allocated_count + 1

    savepoint = db.begin_nested()
    try:
        db.flush()
        savepoint.commit()
    except IntegrityError as exc:  # 边界：并发写入命中 GiST 排他约束
        savepoint.rollback()
        raise IpamConflict(
            f"IP {normalized} 在当前时段已被占用，请刷新后重试",
            details={"ip": normalized, "subnet_id": str(subnet.id)},
        ) from exc

    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE" if released else "CREATE",
        business_type="device_ip",
        business_id=str(binding.id),
        old_value={"released": released} if released else None,
        new_value={
            "device_id": str(device.id),
            "device_code": device.device_code,
            "subnet_id": str(subnet.id),
            "cidr": str(subnet.cidr),
            "ip_address": normalized,
        },
        reason=reason,
    )
    db.flush()
    return {
        "binding": binding_payload(binding, subnet, device),
        "released": released,
        "subnet": {
            "id": str(subnet.id),
            "cidr": str(subnet.cidr),
            "allocated_count": subnet.allocated_count,
            "remaining_capacity": max(
                0, subnet.usable_count - subnet.reserved_count - subnet.allocated_count
            ),
        },
    }


def release_device_ip(
    db: Session,
    device_id: uuid.UUID,
    binding_id: uuid.UUID,
    *,
    reason: str,
    operator: str | None = None,
) -> dict[str, Any]:
    """释放设备当前生效的 IP 绑定，保留历史记录。"""
    device = db.get(Device, device_id)
    if device is None:
        raise NotFoundError("设备不存在", details={"device_id": str(device_id)})
    binding = db.get(DeviceIp, binding_id)
    if binding is None or binding.device_id != device.id:
        raise NotFoundError("IP 绑定不存在", details={"binding_id": str(binding_id)})
    if binding.binding_status != "ACTIVE":
        raise IpamConflict(
            "该绑定已释放，不能重复操作",
            details={"binding_id": str(binding.id), "binding_status": binding.binding_status},
        )

    subnet = db.scalar(select(Subnet).where(Subnet.id == binding.subnet_id).with_for_update())
    now = _now()
    binding.binding_status = "RELEASED"
    binding.valid_to = now
    if subnet is not None:
        subnet.allocated_count = max(0, subnet.allocated_count - 1)

    record_audit(
        db,
        operator=operator,
        operation_type="DELETE",
        business_type="device_ip",
        business_id=str(binding.id),
        old_value={
            "device_id": str(device.id),
            "device_code": device.device_code,
            "ip_address": text(binding.ip_address),
            "subnet_id": str(binding.subnet_id),
        },
        new_value={"binding_status": binding.binding_status},
        reason=reason,
    )
    db.flush()
    return {
        "binding": binding_payload(binding, subnet, device),
        "subnet": (
            {
                "id": str(subnet.id),
                "cidr": str(subnet.cidr),
                "allocated_count": subnet.allocated_count,
                "remaining_capacity": max(
                    0, subnet.usable_count - subnet.reserved_count - subnet.allocated_count
                ),
            }
            if subnet is not None
            else None
        ),
    }
