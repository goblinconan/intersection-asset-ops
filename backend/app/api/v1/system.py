"""健康检查与就绪探针。"""

import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.db import check_database

logger = logging.getLogger(__name__)

router = APIRouter(tags=["system"])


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
