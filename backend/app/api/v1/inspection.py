"""现场巡检接口：计划维护、任务执行与异常转工单（不含设备控制）。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.inspection import (
    InspectionCancel,
    InspectionComplete,
    InspectionPlanCreate,
    InspectionPlanUpdate,
    InspectionStart,
    InspectionTaskCreate,
)
from app.schemas.pagination import PageParams
from app.services.inspection.tasks import (
    cancel_task,
    complete_task,
    create_plan,
    create_task,
    get_plan_detail,
    get_plan_or_404,
    get_task_detail,
    get_task_or_404,
    list_plans,
    list_tasks,
    start_task,
    task_summary,
    update_plan,
)

router = APIRouter(prefix="/inspection", tags=["inspection"])

ScopeType = Literal["GENERAL", "SITE", "ASSET"]
TaskStatus = Literal["PLANNED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]


@router.get("/plans", summary="巡检计划列表（分页）")
def list_plans_api(
    keyword: str | None = Query(default=None, max_length=100),
    enabled: bool | None = Query(default=None),
    scope_type: ScopeType | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_plans(db, params=params, keyword=keyword, enabled=enabled, scope_type=scope_type).as_dict()


@router.post("/plans", status_code=201, summary="新建巡检计划")
def create_plan_api(
    payload: InspectionPlanCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_plan(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/plans/{plan_id}", summary="更新巡检计划")
def update_plan_api(
    plan_id: UUID,
    payload: InspectionPlanUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_plan(db, plan_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/tasks/summary", summary="巡检任务统计")
def task_summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return task_summary(db)


@router.get("/tasks", summary="巡检任务列表（分页）")
def list_tasks_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: TaskStatus | None = Query(default=None),
    assignee: str | None = Query(default=None, max_length=100),
    mine: bool = Query(default=False, description="仅看指派给自己的任务"),
    plan_id: UUID | None = Query(default=None),
    site_id: UUID | None = Query(default=None),
    asset_id: UUID | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_tasks(
        db,
        params=params,
        keyword=keyword,
        status=status,
        assignee=user.username if mine else assignee,
        plan_id=plan_id,
        site_id=site_id,
        asset_id=asset_id,
    ).as_dict()


@router.post("/tasks", status_code=201, summary="创建巡检任务")
def create_task_api(
    payload: InspectionTaskCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_task(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/tasks/{task_id}", summary="巡检任务详情")
def task_detail_api(
    task_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_task_detail(db, get_task_or_404(db, task_id))


@router.post("/tasks/{task_id}/start", summary="开始巡检")
def start_task_api(
    task_id: UUID,
    payload: InspectionStart,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = start_task(db, task_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/tasks/{task_id}/complete", summary="提交巡检结果")
def complete_task_api(
    task_id: UUID,
    payload: InspectionComplete,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = complete_task(db, task_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/tasks/{task_id}/cancel", summary="取消巡检任务")
def cancel_task_api(
    task_id: UUID,
    payload: InspectionCancel,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = cancel_task(db, task_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/plans/{plan_id}", summary="巡检计划详情")
def plan_detail_api(
    plan_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_plan_detail(db, get_plan_or_404(db, plan_id))
