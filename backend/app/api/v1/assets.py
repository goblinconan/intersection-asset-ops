"""资产台账接口：查询、建档、更新、状态迁移、领用与归还。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.asset_master import (
    AssetAssign,
    AssetCreate,
    AssetReturn,
    AssetTransition,
    AssetUpdate,
)
from app.schemas.pagination import PageParams
from app.services.asset_master.assets import (
    asset_options,
    asset_summary,
    assign_asset,
    create_asset,
    get_asset_detail,
    list_assets,
    return_asset,
    transition_asset,
    update_asset,
)

router = APIRouter(prefix="/assets", tags=["assets"])

AssetStatus = Literal[
    "DRAFT",
    "REGISTERED",
    "IN_STOCK",
    "ASSIGNED",
    "INSTALLING",
    "ACTIVE",
    "MAINTENANCE",
    "RETIRED",
    "DISPOSED",
]


@router.get("", summary="资产台账列表（分页）")
def list_api(
    keyword: str | None = Query(default=None, max_length=100),
    site_id: UUID | None = Query(default=None),
    category_id: UUID | None = Query(default=None),
    model_id: UUID | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    status: AssetStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_assets(
        db,
        params=params,
        keyword=keyword,
        site_id=site_id,
        category_id=category_id,
        model_id=model_id,
        organization_id=organization_id,
        status=status,
    )
    return page.as_dict()


@router.post("", status_code=201, summary="新建资产（初始状态 DRAFT）")
def create_api(
    payload: AssetCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_asset(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/options", summary="资产下拉选项")
def options_api(
    status: AssetStatus | None = Query(default=None),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return asset_options(db, status=status)


@router.get("/summary", summary="资产状态与分类统计")
def summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return asset_summary(db)


@router.get("/{asset_id}", summary="资产详情（含生命周期与领用记录）")
def detail_api(
    asset_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_asset_detail(db, asset_id)


@router.patch("/{asset_id}", summary="更新资产基础信息")
def update_api(
    asset_id: UUID,
    payload: AssetUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_asset(db, asset_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/{asset_id}/transitions", summary="资产状态迁移（按状态机校验）")
def transition_api(
    asset_id: UUID,
    payload: AssetTransition,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = transition_asset(db, asset_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/{asset_id}/assign", summary="资产领用")
def assign_api(
    asset_id: UUID,
    payload: AssetAssign,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = assign_asset(db, asset_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/{asset_id}/return", summary="资产归还")
def return_api(
    asset_id: UUID,
    payload: AssetReturn,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = return_asset(db, asset_id, payload, operator=user.username)
    db.commit()
    return result
