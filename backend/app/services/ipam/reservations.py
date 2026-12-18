"""保留地址维护：网关之外的互联地址、管理地址等不可分配地址。

保留状态与地址段 reserved_count 计数保持同步；已释放的保留记录重新启用而不是新建，
避免 (subnet_id, ip_address) 唯一约束冲突。
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import DeviceIp, IpReservation, Subnet
from app.services.catalog.common import iso, text
from app.services.ipam.audit import record as record_audit
from app.services.ipam.errors import IpamConflict
from app.services.ipam.subnet import validate_assignable


def reservation_payload(reservation: IpReservation) -> dict[str, Any]:
    return {
        "id": str(reservation.id),
        "subnet_id": str(reservation.subnet_id),
        "ip_address": text(reservation.ip_address),
        "reason": reservation.reason,
        "status": reservation.status,
        "created_by": reservation.created_by,
        "created_at": iso(reservation.created_at),
    }


def _reserved_addresses(db: Session, subnet_id: uuid.UUID) -> set[str]:
    rows = db.scalars(
        select(IpReservation.ip_address).where(
            IpReservation.subnet_id == subnet_id, IpReservation.status == "RESERVED"
        )
    ).all()
    return {str(row) for row in rows}


def create_reservation(
    db: Session,
    subnet_id: uuid.UUID,
    *,
    ip_address: str,
    reason: str,
    operator: str | None = None,
) -> dict[str, Any]:
    """在地址段内新增保留地址，网关与已分配地址不能重复保留。"""
    subnet = db.scalar(select(Subnet).where(Subnet.id == subnet_id).with_for_update())
    if subnet is None:
        raise NotFoundError("地址段不存在", details={"subnet_id": str(subnet_id)})
    if subnet.status == "DISABLED":
        raise IpamConflict("停用的地址段不能维护保留地址", details={"subnet_id": str(subnet.id)})

    normalized = validate_assignable(subnet, ip_address, reserved_ips=_reserved_addresses(db, subnet.id))
    occupant = db.scalar(
        select(DeviceIp).where(
            DeviceIp.subnet_id == subnet.id,
            DeviceIp.ip_address == normalized,
            DeviceIp.binding_status == "ACTIVE",
        )
    )
    if occupant is not None:
        raise IpamConflict(
            f"IP {normalized} 当前已分配给设备，不能保留",
            details={"ip": normalized, "binding_id": str(occupant.id)},
        )
    if subnet.reserved_count + subnet.allocated_count >= subnet.usable_count:
        raise IpamConflict(
            "地址段已无空闲地址可用于保留",
            details={"subnet_id": str(subnet.id), "usable_count": subnet.usable_count},
        )

    existing = db.scalar(
        select(IpReservation).where(
            IpReservation.subnet_id == subnet.id, IpReservation.ip_address == normalized
        )
    )
    if existing is not None:
        # 唯一约束下只能复用历史记录：状态转回保留并更新原因
        existing.status = "RESERVED"
        existing.reason = reason
        existing.created_by = operator
        reservation = existing
    else:
        reservation = IpReservation(
            subnet_id=subnet.id,
            ip_address=normalized,
            reason=reason,
            status="RESERVED",
            created_by=operator,
        )
        db.add(reservation)
    subnet.reserved_count = subnet.reserved_count + 1
    db.flush()

    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="ip_reservation",
        business_id=str(reservation.id),
        new_value={
            "subnet_id": str(subnet.id),
            "cidr": str(subnet.cidr),
            "ip_address": normalized,
            "reason": reason,
        },
        reason=reason,
    )
    db.flush()
    return {
        "reservation": reservation_payload(reservation),
        "subnet": {
            "id": str(subnet.id),
            "cidr": str(subnet.cidr),
            "reserved_count": subnet.reserved_count,
            "remaining_capacity": max(
                0, subnet.usable_count - subnet.reserved_count - subnet.allocated_count
            ),
        },
    }


def release_reservation(
    db: Session,
    subnet_id: uuid.UUID,
    reservation_id: uuid.UUID,
    *,
    reason: str,
    operator: str | None = None,
) -> dict[str, Any]:
    """释放保留地址，恢复为可分配。"""
    subnet = db.scalar(select(Subnet).where(Subnet.id == subnet_id).with_for_update())
    if subnet is None:
        raise NotFoundError("地址段不存在", details={"subnet_id": str(subnet_id)})
    reservation = db.get(IpReservation, reservation_id)
    if reservation is None or reservation.subnet_id != subnet.id:
        raise NotFoundError("保留地址不存在", details={"reservation_id": str(reservation_id)})
    if reservation.status != "RESERVED":
        raise IpamConflict(
            "该地址已释放保留，不能重复操作",
            details={"reservation_id": str(reservation.id), "status": reservation.status},
        )

    reservation.status = "RELEASED"
    subnet.reserved_count = max(0, subnet.reserved_count - 1)
    record_audit(
        db,
        operator=operator,
        operation_type="DELETE",
        business_type="ip_reservation",
        business_id=str(reservation.id),
        old_value={
            "subnet_id": str(subnet.id),
            "cidr": str(subnet.cidr),
            "ip_address": text(reservation.ip_address),
            "reason": reservation.reason,
        },
        new_value={"status": reservation.status},
        reason=reason,
    )
    db.flush()
    return {
        "reservation": reservation_payload(reservation),
        "subnet": {
            "id": str(subnet.id),
            "cidr": str(subnet.cidr),
            "reserved_count": subnet.reserved_count,
            "remaining_capacity": max(
                0, subnet.usable_count - subnet.reserved_count - subnet.allocated_count
            ),
        },
    }
