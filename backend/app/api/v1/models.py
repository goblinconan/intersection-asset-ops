"""设备分类与型号接口：资产目录维护。"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.asset_master import (
    AssetCategoryCreate,
    AssetCategoryUpdate,
    DeviceModelCreate,
    DeviceModelUpdate,
)
from app.schemas.pagination import PageParams
from app.services.asset_master.catalog import (
    category_options,
    create_asset_category,
    create_device_model,
    list_asset_categories,
    list_device_models,
    model_options,
    update_asset_category,
    update_device_model,
)

router = APIRouter(prefix="/models", tags=["asset-models"])


@router.get("/categories", summary="设备分类列表（分页）")
def list_categories_api(
    keyword: str | None = Query(default=None, max_length=100),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_asset_categories(db, params=params, keyword=keyword)
    return page.as_dict()


@router.post("/categories", status_code=201, summary="新建设备分类")
def create_category_api(
    payload: AssetCategoryCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_asset_category(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/categories/{category_id}", summary="更新设备分类")
def update_category_api(
    category_id: UUID,
    payload: AssetCategoryUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_asset_category(db, category_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("", summary="设备型号列表（分页）")
def list_models_api(
    keyword: str | None = Query(default=None, max_length=100),
    category_id: UUID | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_device_models(db, params=params, keyword=keyword, category_id=category_id)
    return page.as_dict()


@router.post("", status_code=201, summary="新建设备型号")
def create_model_api(
    payload: DeviceModelCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_device_model(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/{model_id}", summary="更新设备型号")
def update_model_api(
    model_id: UUID,
    payload: DeviceModelUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_device_model(db, model_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/options", summary="分类与型号下拉选项")
def options_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return {"categories": category_options(db), "models": model_options(db)}
