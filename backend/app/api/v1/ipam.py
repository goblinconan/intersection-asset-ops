"""IP 规划接口：自动规划预览与确认落库。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.security import PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.ipam import PlanRequest
from app.services.ipam.planner import commit_plan, preview_plan

router = APIRouter(prefix="/ipam", tags=["ipam"])


@router.post("/plan", summary="自动规划预览（不写库）")
def plan_preview(
    payload: PlanRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return preview_plan(db, **payload.as_service_kwargs())


@router.post("/plan/commit", summary="确认自动规划并落库")
def plan_commit(
    payload: PlanRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = commit_plan(db, **payload.as_service_kwargs(), operator=user.username)
    db.commit()
    return result
