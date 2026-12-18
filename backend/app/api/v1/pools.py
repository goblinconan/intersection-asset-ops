"""地址池接口：列表、详情与基础维护。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.catalog import PoolCreate, PoolUpdate
from app.schemas.pagination import PageParams
from app.services.catalog.resources import (
    create_pool,
    get_pool_detail,
    list_pools,
    update_pool,
)

router = APIRouter(prefix="/pools", tags=["pools"])

PoolStatus = Literal["ACTIVE", "RESERVED", "DISABLED"]


@router.get("", summary="地址池列表（分页，含使用率）")
def list_api(
    keyword: str | None = Query(default=None, max_length=100),
    network_domain_id: UUID | None = Query(default=None),
    status: PoolStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_pools(
        db,
        params=params,
        keyword=keyword,
        network_domain_id=network_domain_id,
        status=status,
    )
    return page.as_dict()


@router.post("", status_code=201, summary="新建地址池")
def create_api(
    payload: PoolCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_pool(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/{pool_id}", summary="地址池详情（含已划分子网）")
def detail_api(
    pool_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_pool_detail(db, pool_id)


@router.patch("/{pool_id}", summary="更新地址池名称、状态与说明")
def update_api(
    pool_id: UUID,
    payload: PoolUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_pool(db, pool_id, payload, operator=user.username)
    db.commit()
    return result
