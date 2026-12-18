"""工单接口：建档、更新、状态流转与统计。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.itsm import WorkOrderCreate, WorkOrderTransition, WorkOrderUpdate
from app.schemas.pagination import PageParams
from app.services.itsm.work_orders import (
    create_work_order,
    get_work_order_detail,
    list_work_orders,
    transition_work_order,
    update_work_order,
    work_order_summary,
)

router = APIRouter(prefix="/work-orders", tags=["work-orders"])

WorkOrderType = Literal["FAULT", "MAINTENANCE", "SERVICE_REQUEST", "INSPECTION"]
WorkOrderPriority = Literal["LOW", "MEDIUM", "HIGH", "URGENT"]
WorkOrderStatus = Literal[
    "OPEN", "ASSIGNED", "IN_PROGRESS", "PENDING_VERIFY", "CLOSED", "CANCELLED"
]


@router.get("", summary="工单列表（分页）")
def list_work_orders_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: WorkOrderStatus | None = Query(default=None),
    priority: WorkOrderPriority | None = Query(default=None),
    work_order_type: WorkOrderType | None = Query(default=None),
    asset_id: UUID | None = Query(default=None),
    assignee: str | None = Query(default=None, max_length=100),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_work_orders(
        db,
        params=params,
        keyword=keyword,
        status=status,
        priority=priority,
        work_order_type=work_order_type,
        asset_id=asset_id,
        assignee=assignee,
    ).as_dict()


@router.post("", status_code=201, summary="新建工单")
def create_work_order_api(
    payload: WorkOrderCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_work_order(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/summary", summary="工单统计")
def work_order_summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return work_order_summary(db)


@router.get("/{work_order_id}", summary="工单详情")
def work_order_detail_api(
    work_order_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_work_order_detail(db, work_order_id)


@router.patch("/{work_order_id}", summary="更新工单")
def update_work_order_api(
    work_order_id: UUID,
    payload: WorkOrderUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_work_order(db, work_order_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/{work_order_id}/transitions", summary="工单状态流转")
def transition_work_order_api(
    work_order_id: UUID,
    payload: WorkOrderTransition,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = transition_work_order(db, work_order_id, payload, operator=user.username)
    db.commit()
    return result
