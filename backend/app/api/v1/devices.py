"""设备接口：按路口、类型与状态查询，附带当前 IP。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.pagination import page_params
from app.core.security import UserContext
from app.db import get_db
from app.schemas.pagination import PageParams
from app.services.catalog.devices import get_device_detail, list_devices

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
