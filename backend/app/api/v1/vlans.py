"""VLAN 接口：按网络域与状态查询，并带出所属路口。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.pagination import page_params
from app.core.security import UserContext
from app.db import get_db
from app.schemas.pagination import PageParams
from app.services.catalog.resources import list_vlans

router = APIRouter(prefix="/vlans", tags=["vlans"])

VlanStatus = Literal["AVAILABLE", "IN_USE", "RESERVED", "DISABLED"]


@router.get("", summary="VLAN 列表（分页）")
def list_api(
    keyword: str | None = Query(default=None, max_length=100, description="VLAN 名称或编号"),
    network_domain_id: UUID | None = Query(default=None),
    status: VlanStatus | None = Query(default=None),
    locked: bool | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_vlans(
        db,
        params=params,
        keyword=keyword,
        network_domain_id=network_domain_id,
        status=status,
        locked=locked,
    )
    return page.as_dict()
