"""智能辅助接口：规则引擎建议的生成、查询与处置（只读分析，不控制设备）。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import CHANGE_REQUEST_ROLES, OPERATION_ROLES, UserContext
from app.db import get_db
from app.schemas.ai import RecommendationStatusUpdate
from app.schemas.pagination import PageParams
from app.services.ai.recommendations import (
    generate_recommendations,
    list_recommendations,
    recommendation_summary,
    update_recommendation_status,
)

router = APIRouter(prefix="/ai", tags=["ai"])

Category = Literal["ALERT", "DEVICE", "INVENTORY", "WORK_ORDER"]
Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
RecommendationStatus = Literal["NEW", "ACKNOWLEDGED", "DISMISSED", "RESOLVED"]


@router.get("/recommendations", summary="辅助建议列表（分页）")
def list_recommendations_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: RecommendationStatus | None = Query(default=None),
    category: Category | None = Query(default=None),
    severity: Severity | None = Query(default=None),
    asset_id: UUID | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_recommendations(
        db,
        params=params,
        keyword=keyword,
        status=status,
        category=category,
        severity=severity,
        asset_id=asset_id,
    ).as_dict()


@router.post("/recommendations/generate", summary="运行规则引擎生成建议")
def generate_recommendations_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*CHANGE_REQUEST_ROLES)),
) -> dict:
    result = generate_recommendations(db, operator=user.username)
    db.commit()
    return result


@router.get("/recommendations/summary", summary="辅助建议统计")
def recommendation_summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return recommendation_summary(db)


@router.patch("/recommendations/{recommendation_id}", summary="处置辅助建议")
def update_recommendation_api(
    recommendation_id: UUID,
    payload: RecommendationStatusUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = update_recommendation_status(
        db, recommendation_id, payload.status, operator=user.username
    )
    db.commit()
    return result
