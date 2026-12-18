"""设备接口：按路口、类型与状态查询，并维护设备 IP 绑定。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, UserContext
from app.db import get_db
from app.schemas.operations import DeviceIpBindRequest, DeviceIpReleaseRequest
from app.schemas.pagination import PageParams
from app.services.catalog.devices import get_device_detail, list_devices
from app.services.ipam.assignments import bind_device_ip, release_device_ip

router = APIRouter(prefix="/devices", tags=["devices"])

DeviceStatus = Literal["PLANNED", "ONLINE", "OFFLINE", "FAULT", "RETIRED"]


@router.get("", summary="设备列表（分页，含当前 IP）")
def list_api(
    keyword: str | None = Query(default=None, max_length=100, description="设备编号或名称"),
    intersection_id: UUID | None = Query(default=None),
    device_type_id: UUID | None = Query(default=None),
    status: DeviceStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_devices(
        db,
        params=params,
        keyword=keyword,
        intersection_id=intersection_id,
        device_type_id=device_type_id,
        status=status,
    )
    return page.as_dict()


@router.get("/{device_id}", summary="设备详情（含 IP 绑定历史）")
def detail_api(
    device_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_device_detail(db, device_id)


@router.post("/{device_id}/ips", summary="绑定设备 IP（已有生效绑定时自动换址）")
def bind_ip(
    device_id: UUID,
    payload: DeviceIpBindRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = bind_device_ip(
        db,
        device_id,
        subnet_id=payload.subnet_id,
        ip_address=payload.ip_address,
        reason=payload.reason,
        operator=user.username,
    )
    db.commit()
    return result


@router.post("/{device_id}/ips/{binding_id}/release", summary="释放设备 IP 绑定（保留历史）")
def release_ip(
    device_id: UUID,
    binding_id: UUID,
    payload: DeviceIpReleaseRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = release_device_ip(
        db,
        device_id,
        binding_id,
        reason=payload.reason,
        operator=user.username,
    )
    db.commit()
    return result
