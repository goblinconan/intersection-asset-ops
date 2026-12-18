"""GIS 接口：站点坐标与运维指标总览，供运行大屏使用。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.services.gis.overview import gis_overview

router = APIRouter(prefix="/gis", tags=["gis"])


@router.get("/overview", summary="GIS 与运行大屏总览")
def gis_overview_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return gis_overview(db)
