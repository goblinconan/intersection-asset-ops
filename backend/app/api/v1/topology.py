"""拓扑接口：设备接口、链路与拓扑图。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.pagination import PageParams
from app.schemas.topology import InterfaceCreate, InterfaceUpdate, LinkCreate, LinkUpdate
from app.services.topology.interfaces import (
    create_interface,
    interface_options,
    list_interfaces,
    update_interface,
)
from app.services.topology.links import create_link, list_links, topology_graph, update_link

router = APIRouter(prefix="/topology", tags=["topology"])

InterfaceStatus = Literal["UP", "DOWN", "DISABLED"]
LinkStatus = Literal["PLANNED", "UP", "DOWN", "DISABLED"]


@router.get("/interfaces", summary="设备接口列表（分页）")
def list_interfaces_api(
    asset_id: UUID | None = Query(default=None),
    keyword: str | None = Query(default=None, max_length=100),
    status: InterfaceStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_interfaces(db, params=params, asset_id=asset_id, keyword=keyword, status=status).as_dict()


@router.post("/interfaces", status_code=201, summary="新建设备接口")
def create_interface_api(
    payload: InterfaceCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_interface(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/interfaces/options", summary="接口下拉选项")
def interface_options_api(
    asset_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return interface_options(db, asset_id=asset_id)


@router.patch("/interfaces/{interface_id}", summary="更新设备接口")
def update_interface_api(
    interface_id: UUID,
    payload: InterfaceUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_interface(db, interface_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/links", summary="链路列表（分页）")
def list_links_api(
    status: LinkStatus | None = Query(default=None),
    keyword: str | None = Query(default=None, max_length=100),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_links(db, params=params, status=status, keyword=keyword).as_dict()


@router.post("/links", status_code=201, summary="新建链路")
def create_link_api(
    payload: LinkCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_link(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/links/{link_id}", summary="更新链路")
def update_link_api(
    link_id: UUID,
    payload: LinkUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_link(db, link_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/graph", summary="拓扑图数据（节点与边）")
def graph_api(
    site_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return topology_graph(db, site_id=site_id)
