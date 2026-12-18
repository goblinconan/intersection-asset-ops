"""路口接口：查询、详情与基础维护。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.catalog import IntersectionCreate, IntersectionUpdate
from app.schemas.pagination import PageParams
from app.services.catalog.intersections import (
    create_intersection,
    get_intersection_detail,
    list_intersections,
    update_intersection,
)

router = APIRouter(prefix="/intersections", tags=["intersections"])

IntersectionStatus = Literal["PLANNING", "ACTIVE", "SUSPENDED", "DISABLED"]


@router.get("", summary="路口列表（分页）")
def list_api(
    keyword: str | None = Query(default=None, max_length=100, description="编码或名称模糊匹配"),
    region_id: UUID | None = Query(default=None),
    status: IntersectionStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_intersections(db, params=params, keyword=keyword, region_id=region_id, status=status)
    return page.as_dict()


@router.get("/{intersection_id}", summary="路口详情（含网络、地址段与设备）")
def detail_api(
    intersection_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_intersection_detail(db, intersection_id)


@router.post("", status_code=201, summary="新建路口")
def create_api(
    payload: IntersectionCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_intersection(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/{intersection_id}", summary="更新路口基础信息")
def update_api(
    intersection_id: UUID,
    payload: IntersectionUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_intersection(db, intersection_id, payload, operator=user.username)
    db.commit()
    return result
