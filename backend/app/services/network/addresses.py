"""IP 地址与绑定：分配、绑定、解绑与历史追溯。"""

import ipaddress
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    Asset,
    IpamIpAddress,
    IpamIpBinding,
    IpamIpHistory,
    IpamPrefix,
    TopologyInterface,
)
from app.schemas.network_resources import (
    AddressBind,
    AddressCreate,
    AddressRelease,
    AddressUpdate,
)
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _binding_payload(binding: IpamIpBinding, asset_name: str | None = None) -> dict[str, Any]:
    return {
        "id": str(binding.id),
        "asset_id": str(binding.asset_id) if binding.asset_id else None,
        "asset_name": asset_name,
        "interface_id": str(binding.interface_id) if binding.interface_id else None,
        "status": binding.status,
        "bound_at": iso(binding.bound_at),
        "released_at": iso(binding.released_at),
        "note": binding.note,
    }


def _history_payload(event: IpamIpHistory) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "action": event.action,
        "old_asset_id": str(event.old_asset_id) if event.old_asset_id else None,
        "new_asset_id": str(event.new_asset_id) if event.new_asset_id else None,
        "operator": event.operator,
        "occurred_at": iso(event.occurred_at),
        "note": event.note,
    }


def _payload(
    address: IpamIpAddress,
    *,
    prefix: str | None = None,
    active_binding: IpamIpBinding | None = None,
    asset_name: str | None = None,
) -> dict[str, Any]:
    return {
        "id": str(address.id),
        "prefix_id": str(address.prefix_id),
        "prefix": prefix,
        "address": str(address.address),
        "status": address.status,
        "description": address.description,
        "active_binding": _binding_payload(active_binding, asset_name) if active_binding else None,
        "created_at": iso(address.created_at),
        "updated_at": iso(address.updated_at),
    }


def list_addresses(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    prefix_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(func.host(IpamIpAddress.address).ilike(pattern), IpamIpAddress.description.ilike(pattern))
        )
    if prefix_id is not None:
        filters.append(IpamIpAddress.prefix_id == prefix_id)
    if status:
        filters.append(IpamIpAddress.status == status)

    total = db.scalar(select(func.count(IpamIpAddress.id)).where(*filters)) or 0
    rows = db.execute(
        select(IpamIpAddress, IpamPrefix.prefix, IpamIpBinding, Asset.name)
        .outerjoin(IpamPrefix, IpamIpAddress.prefix_id == IpamPrefix.id)
        .outerjoin(
            IpamIpBinding,
            (IpamIpBinding.ip_id == IpamIpAddress.id) & (IpamIpBinding.status == "ACTIVE"),
        )
        .outerjoin(Asset, IpamIpBinding.asset_id == Asset.id)
        .where(*filters)
        .order_by(IpamIpAddress.address)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        _payload(
            address, prefix=str(prefix) if prefix else None, active_binding=binding, asset_name=asset_name
        )
        for address, prefix, binding, asset_name in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def get_address_detail(db: Session, address_id: uuid.UUID) -> dict[str, Any]:
    address = db.get(IpamIpAddress, address_id)
    if address is None:
        raise NotFoundError("IP 地址不存在", details={"address_id": str(address_id)})
    prefix = db.get(IpamPrefix, address.prefix_id)
    binding_rows = db.execute(
        select(IpamIpBinding, Asset.name)
        .outerjoin(Asset, IpamIpBinding.asset_id == Asset.id)
        .where(IpamIpBinding.ip_id == address.id)
        .order_by(IpamIpBinding.bound_at.desc())
    ).all()
    history = db.scalars(
        select(IpamIpHistory)
        .where(IpamIpHistory.ip_id == address.id)
        .order_by(IpamIpHistory.occurred_at.desc())
    ).all()
    active = next((binding for binding, _ in binding_rows if binding.status == "ACTIVE"), None)
    payload = _payload(
        address,
        prefix=str(prefix.prefix) if prefix else None,
        active_binding=active,
        asset_name=next((name for binding, name in binding_rows if binding is active), None),
    )
    payload["bindings"] = [_binding_payload(binding, name) for binding, name in binding_rows]
    payload["history"] = [_history_payload(event) for event in history]
    return payload


def _network_of(db: Session, prefix_id: uuid.UUID) -> ipaddress.IPv4Network:
    prefix = db.get(IpamPrefix, prefix_id)
    if prefix is None:
        raise NotFoundError("网段不存在", details={"prefix_id": str(prefix_id)})
    return ipaddress.ip_network(str(prefix.prefix), strict=False)


def create_address(db: Session, payload: AddressCreate, *, operator: str | None = None) -> dict[str, Any]:
    network = _network_of(db, payload.prefix_id)
    ip = ipaddress.ip_address(str(payload.address))
    if ip.version != 4 or ip not in network:
        raise ValidationAppError(
            "IP 地址必须位于所属网段内",
            details={"address": str(ip), "prefix": str(network)},
        )
    if ip in (network.network_address, network.broadcast_address):
        raise ValidationAppError("不能登记网络地址或广播地址", details={"address": str(ip)})
    exists = db.scalar(
        select(IpamIpAddress.id).where(
            IpamIpAddress.prefix_id == payload.prefix_id, IpamIpAddress.address == str(ip)
        )
    )
    if exists is not None:
        raise ConflictError("该网段下 IP 地址已存在", details={"address": str(ip)})

    address = IpamIpAddress(
        prefix_id=payload.prefix_id,
        address=str(ip),
        status=payload.status,
        description=payload.description,
    )
    db.add(address)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="ipam.ip_address",
        business_id=str(address.id),
        new_value={"address": str(address.address), "status": address.status},
        reason="新建 IP 记录",
    )
    return get_address_detail(db, address.id)


def update_address(
    db: Session, address_id: uuid.UUID, payload: AddressUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    address = db.get(IpamIpAddress, address_id)
    if address is None:
        raise NotFoundError("IP 地址不存在", details={"address_id": str(address_id)})
    if payload.status is not None and payload.status != address.status:
        active = db.scalar(
            select(IpamIpBinding.id).where(
                IpamIpBinding.ip_id == address.id, IpamIpBinding.status == "ACTIVE"
            )
        )
        if active is not None and payload.status not in ("ASSIGNED",):
            raise ConflictError("IP 存在有效绑定，请先解绑", details={"address_id": str(address_id)})

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(address, payload, required={"status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="ipam.ip_address",
        business_id=str(address.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新 IP 记录",
    )
    return get_address_detail(db, address.id)


def bind_address(
    db: Session, address_id: uuid.UUID, payload: AddressBind, *, operator: str | None = None
) -> dict[str, Any]:
    address = db.get(IpamIpAddress, address_id)
    if address is None:
        raise NotFoundError("IP 地址不存在", details={"address_id": str(address_id)})
    if address.status == "ASSIGNED":
        raise ConflictError("IP 已存在有效绑定", details={"address_id": str(address_id)})
    ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")
    if payload.interface_id is not None:
        interface = db.get(TopologyInterface, payload.interface_id)
        if interface is None:
            raise NotFoundError("接口不存在", details={"interface_id": str(payload.interface_id)})
        if interface.asset_id != payload.asset_id:
            raise ValidationAppError("接口不属于该资产", details={"interface_id": str(payload.interface_id)})

    had_history = (
        db.scalar(select(func.count(IpamIpHistory.id)).where(IpamIpHistory.ip_id == address.id)) or 0
    )
    binding = IpamIpBinding(
        ip_id=address.id,
        asset_id=payload.asset_id,
        interface_id=payload.interface_id,
        status="ACTIVE",
        bound_at=datetime.now(UTC),
        note=payload.note,
    )
    db.add(binding)
    old_status = address.status
    address.status = "ASSIGNED"
    db.add(
        IpamIpHistory(
            ip_id=address.id,
            new_asset_id=payload.asset_id,
            action="REBIND" if had_history else "BIND",
            operator=operator,
            note=payload.note,
        )
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="ipam.ip_address",
        business_id=str(address.id),
        old_value={"status": old_status},
        new_value={"status": address.status, "asset_id": str(payload.asset_id)},
        reason="IP 绑定",
    )
    return get_address_detail(db, address.id)


def release_address(
    db: Session, address_id: uuid.UUID, payload: AddressRelease, *, operator: str | None = None
) -> dict[str, Any]:
    address = db.get(IpamIpAddress, address_id)
    if address is None:
        raise NotFoundError("IP 地址不存在", details={"address_id": str(address_id)})
    binding = db.scalar(
        select(IpamIpBinding).where(IpamIpBinding.ip_id == address.id, IpamIpBinding.status == "ACTIVE")
    )
    if binding is None:
        raise ConflictError("IP 没有有效绑定", details={"address_id": str(address_id)})

    binding.status = "RELEASED"
    binding.released_at = datetime.now(UTC)
    if payload.note:
        binding.note = payload.note
    old_status = address.status
    address.status = "RELEASED"
    db.add(
        IpamIpHistory(
            ip_id=address.id,
            old_asset_id=binding.asset_id,
            action="UNBIND",
            operator=operator,
            note=payload.note,
        )
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="ipam.ip_address",
        business_id=str(address.id),
        old_value={"status": old_status, "asset_id": str(binding.asset_id) if binding.asset_id else None},
        new_value={"status": address.status},
        reason="IP 解绑",
    )
    return get_address_detail(db, address.id)
