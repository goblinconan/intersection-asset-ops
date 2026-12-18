"""监控接口：监控源、资产映射、状态快照与总览。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.monitoring import MappingCreate, MappingUpdate, SnapshotCreate, SourceCreate, SourceUpdate
from app.schemas.pagination import PageParams
from app.services.monitoring.mappings import create_mapping, list_mappings, update_mapping
from app.services.monitoring.snapshots import list_snapshots, monitoring_summary, report_snapshot
from app.services.monitoring.sources import (
    create_source,
    get_source_detail,
    list_sources,
    source_options,
    update_source,
)

router = APIRouter(prefix="/monitoring", tags=["monitoring"])

SourceType = Literal["ZABBIX", "LIBRENMS", "SNMP", "MANUAL"]
SourceStatus = Literal["ACTIVE", "DISABLED"]
SnapshotState = Literal["ONLINE", "OFFLINE", "UNKNOWN"]


# ===== 监控源 =====
@router.get("/sources", summary="监控源列表（分页）")
def list_sources_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: SourceStatus | None = Query(default=None),
    source_type: SourceType | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_sources(
        db, params=params, keyword=keyword, status=status, source_type=source_type
    ).as_dict()


@router.post("/sources", status_code=201, summary="新建监控源")
def create_source_api(
    payload: SourceCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_source(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/sources/options", summary="监控源下拉选项")
def source_options_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return source_options(db)


@router.get("/sources/{source_id}", summary="监控源详情")
def source_detail_api(
    source_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_source_detail(db, source_id)


@router.patch("/sources/{source_id}", summary="更新监控源")
def update_source_api(
    source_id: UUID,
    payload: SourceUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_source(db, source_id, payload, operator=user.username)
    db.commit()
    return result


# ===== 资产映射 =====
@router.get("/mappings", summary="监控资产映射列表（分页）")
def list_mappings_api(
    keyword: str | None = Query(default=None, max_length=100),
    asset_id: UUID | None = Query(default=None),
    source_id: UUID | None = Query(default=None),
    status: SourceStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_mappings(
        db,
        params=params,
        keyword=keyword,
        asset_id=asset_id,
        source_id=source_id,
        status=status,
    ).as_dict()


@router.post("/mappings", status_code=201, summary="新建监控资产映射")
def create_mapping_api(
    payload: MappingCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_mapping(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/mappings/{mapping_id}", summary="更新监控资产映射")
def update_mapping_api(
    mapping_id: UUID,
    payload: MappingUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_mapping(db, mapping_id, payload, operator=user.username)
    db.commit()
    return result


# ===== 状态快照 =====
@router.get("/snapshots", summary="设备状态快照列表（分页）")
def list_snapshots_api(
    asset_id: UUID | None = Query(default=None),
    source_id: UUID | None = Query(default=None),
    state: SnapshotState | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_snapshots(
        db, params=params, asset_id=asset_id, source_id=source_id, state=state
    ).as_dict()


@router.post("/snapshots", status_code=201, summary="上报设备状态快照")
def report_snapshot_api(
    payload: SnapshotCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = report_snapshot(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/summary", summary="监控与设备状态总览")
def monitoring_summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return monitoring_summary(db)
