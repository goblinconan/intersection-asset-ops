"""组织与区域接口：列表、详情维护与下拉选项。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.asset_master import (
    OrgOrganizationCreate,
    OrgOrganizationUpdate,
    OrgRegionCreate,
    OrgRegionUpdate,
)
from app.schemas.pagination import PageParams
from app.services.asset_master.organizations import (
    create_organization,
    create_region,
    list_organizations,
    list_regions,
    organization_options,
    region_options,
    region_summary,
    update_organization,
    update_region,
)

router = APIRouter(prefix="/orgs", tags=["asset-orgs"])

EnabledStatus = Literal["ACTIVE", "DISABLED"]
OrgType = Literal["GOV", "COMPANY", "DEPARTMENT"]


@router.get("/organizations", summary="组织列表（分页）")
def list_organizations_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: EnabledStatus | None = Query(default=None),
    org_type: OrgType | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_organizations(db, params=params, keyword=keyword, status=status, org_type=org_type)
    return page.as_dict()


@router.post("/organizations", status_code=201, summary="新建组织")
def create_organization_api(
    payload: OrgOrganizationCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_organization(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/organizations/{organization_id}", summary="更新组织")
def update_organization_api(
    organization_id: UUID,
    payload: OrgOrganizationUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_organization(db, organization_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/regions", summary="区域列表（分页）")
def list_regions_api(
    keyword: str | None = Query(default=None, max_length=100),
    organization_id: UUID | None = Query(default=None),
    status: EnabledStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_regions(
        db,
        params=params,
        keyword=keyword,
        organization_id=organization_id,
        status=status,
    )
    return page.as_dict()


@router.post("/regions", status_code=201, summary="新建区域")
def create_region_api(
    payload: OrgRegionCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_region(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/regions/{region_id}", summary="更新区域")
def update_region_api(
    region_id: UUID,
    payload: OrgRegionUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_region(db, region_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/options", summary="组织与区域下拉选项")
def options_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return {"organizations": organization_options(db), "regions": region_options(db)}


@router.get("/summary", summary="组织与区域统计")
def summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return region_summary(db)
