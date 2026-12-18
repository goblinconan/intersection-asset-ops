"""健康检查、就绪探针与系统管理接口（参数维护、备份记录）。"""

import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.pagination import page_params
from app.core.config import settings
from app.core.security import OPERATION_ROLES, UserContext
from app.db import check_database, get_db
from app.schemas.operations import SystemConfigUpdateRequest
from app.schemas.pagination import PageParams
from app.services.operations.backups import get_backup, list_backups
from app.services.operations.configs import list_configs, update_config

logger = logging.getLogger(__name__)

router = APIRouter(tags=["system"])
settings_router = APIRouter(prefix="/system", tags=["settings"])


@router.get("/health", summary="存活探针")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "env": settings.app_env,
    }


@router.get("/health/ready", summary="就绪探针（含数据库连通）")
def ready() -> JSONResponse:
    try:
        check_database()
    except Exception as exc:  # 边界：探针必须返回结构化结果而非抛栈
        logger.warning("数据库不可用：%s", exc)
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": "down", "detail": str(exc)},
        )
    return JSONResponse(status_code=200, content={"status": "ready", "database": "up"})


BackupType = Literal["FULL", "DIFF", "INCR", "WAL_ARCHIVE", "EXCEL_SNAPSHOT", "CONFIG"]
BackupStatus = Literal["RUNNING", "SUCCESS", "FAILED"]


@settings_router.get("/configs", summary="系统参数列表")
def list_configs_api(
    group_name: str | None = Query(default=None, max_length=50, description="按参数分组筛选"),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    items = list_configs(db, group_name=group_name)
    return {"items": items, "total": len(items)}


@settings_router.patch("/configs/{key}", summary="更新系统参数")
def update_config_api(
    key: str,
    payload: SystemConfigUpdateRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = update_config(db, key, payload.value, operator=user.username)
    db.commit()
    return result


@settings_router.get("/backups", summary="备份记录列表（分页）")
def list_backups_api(
    backup_type: BackupType | None = Query(default=None),
    status: BackupStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    page = list_backups(db, params=params, backup_type=backup_type, status=status)
    return page.as_dict()


@settings_router.get("/backups/{backup_id}", summary="备份记录详情")
def backup_detail_api(
    backup_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    return get_backup(db, backup_id)
