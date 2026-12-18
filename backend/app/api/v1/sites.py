"""路口与位置接口：路口、机房、机柜维护。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.asset_master import (
    RackCreate,
    RackUpdate,
    RoomCreate,
    RoomUpdate,
    SiteCreate,
    SiteUpdate,
)
from app.schemas.pagination import PageParams
from app.services.asset_master.sites import (
    create_rack,
    create_room,
    create_site,
    get_site_detail,
    list_rooms,
    list_sites,
    site_options,
    update_rack,
    update_room,
    update_site,
)

router = APIRouter(prefix="/sites", tags=["asset-sites"])

SiteStatus = Literal["PLANNING", "ACTIVE", "SUSPENDED", "DISABLED"]


@router.get("", summary="路口列表（分页）")
def list_api(
    keyword: str | None = Query(default=None, max_length=100),
    region_id: UUID | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    status: SiteStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_sites(
        db,
        params=params,
        keyword=keyword,
        region_id=region_id,
        organization_id=organization_id,
        status=status,
    )
    return page.as_dict()


@router.post("", status_code=201, summary="新建路口")
def create_api(
    payload: SiteCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_site(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/options", summary="路口下拉选项")
def options_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return site_options(db)


@router.get("/{site_id}", summary="路口详情（含机房、机柜与资产分布）")
def detail_api(
    site_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_site_detail(db, site_id)


@router.patch("/{site_id}", summary="更新路口基础信息")
def update_api(
    site_id: UUID,
    payload: SiteUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_site(db, site_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/{site_id}/rooms", summary="路口下机房列表（含机柜）")
def list_rooms_api(
    site_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return list_rooms(db, site_id)


@router.post("/{site_id}/rooms", status_code=201, summary="新建机房")
def create_room_api(
    site_id: UUID,
    payload: RoomCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_room(db, site_id, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/{site_id}/rooms/{room_id}", summary="更新机房")
def update_room_api(
    site_id: UUID,
    room_id: UUID,
    payload: RoomUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_room(db, site_id, room_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/{site_id}/rooms/{room_id}/racks", status_code=201, summary="新建机柜")
def create_rack_api(
    site_id: UUID,
    room_id: UUID,
    payload: RackCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_rack(db, site_id, room_id, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/{site_id}/rooms/{room_id}/racks/{rack_id}", summary="更新机柜")
def update_rack_api(
    site_id: UUID,
    room_id: UUID,
    rack_id: UUID,
    payload: RackUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_rack(db, site_id, room_id, rack_id, payload, operator=user.username)
    db.commit()
    return result
