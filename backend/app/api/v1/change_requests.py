"""变更审批接口：申请、审批、实施与撤销，要求双人复核。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.errors import ForbiddenError
from app.core.security import (
    APPROVAL_ROLES,
    CHANGE_REQUEST_ROLES,
    OPERATION_ROLES,
    UserContext,
)
from app.db import get_db
from app.schemas.operations import (
    ChangeRequestCancelRequest,
    ChangeRequestCreateRequest,
    ChangeRequestImplementRequest,
    ChangeRequestRejectRequest,
    ChangeRequestReviewRequest,
    ChangeRequestType,
    ChangeRequestUpdateRequest,
)
from app.schemas.pagination import PageParams
from app.services.operations.changes import (
    cancel_change_request,
    create_change_request,
    get_change_request,
    implement_change_request,
    list_change_requests,
    review_change_request,
    submit_change_request,
    update_change_request,
)

router = APIRouter(prefix="/change-requests", tags=["change-requests"])

ChangeRequestStatus = Literal["DRAFT", "PENDING", "APPROVED", "REJECTED", "IMPLEMENTED", "CANCELLED"]
ChangeRequestScope = Literal["ALL", "MINE", "PENDING_APPROVAL"]


@router.get("", summary="变更单列表（分页，按视图、状态与类型筛选）")
def list_api(
    scope: ChangeRequestScope = Query(default="ALL", description="MINE 我的申请，PENDING_APPROVAL 待我审批"),
    status: ChangeRequestStatus | None = Query(default=None),
    request_type: ChangeRequestType | None = Query(default=None),
    applicant: str | None = Query(default=None, max_length=100, description="申请人账号或名称，模糊匹配"),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    if scope == "PENDING_APPROVAL" and not user.has_any_role(*APPROVAL_ROLES):
        raise ForbiddenError("当前账号无审批权限", details={"required_roles": list(APPROVAL_ROLES)})
    page = list_change_requests(
        db,
        params=params,
        viewer=user,
        scope=scope,
        status=status,
        request_type=request_type,
        applicant=applicant,
    )
    return page.as_dict()


@router.post("", summary="创建变更申请草稿")
def create_api(
    payload: ChangeRequestCreateRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*CHANGE_REQUEST_ROLES)),
) -> dict:
    result = create_change_request(
        db,
        request_type=payload.request_type,
        target_type=payload.target_type,
        target_id=payload.target_id,
        before_value=payload.before_value,
        after_value=payload.after_value,
        reason=payload.reason,
        applicant=user,
    )
    db.commit()
    return result


@router.get("/{request_id}", summary="变更单详情（含前后值）")
def detail_api(
    request_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_change_request(db, request_id)


@router.patch("/{request_id}", summary="编辑变更草稿（仅申请人）")
def update_api(
    request_id: UUID,
    payload: ChangeRequestUpdateRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*CHANGE_REQUEST_ROLES)),
) -> dict:
    result = update_change_request(
        db,
        request_id,
        changes=payload.model_dump(exclude_unset=True),
        operator=user,
    )
    db.commit()
    return result


@router.post("/{request_id}/submit", summary="提交审批（DRAFT → PENDING）")
def submit_api(
    request_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*CHANGE_REQUEST_ROLES)),
) -> dict:
    result = submit_change_request(db, request_id, operator=user)
    db.commit()
    return result


@router.post("/{request_id}/approve", summary="审批通过（PENDING → APPROVED）")
def approve_api(
    request_id: UUID,
    payload: ChangeRequestReviewRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*APPROVAL_ROLES)),
) -> dict:
    result = review_change_request(db, request_id, approve=True, comment=payload.comment, reviewer=user)
    db.commit()
    return result


@router.post("/{request_id}/reject", summary="审批驳回（PENDING → REJECTED）")
def reject_api(
    request_id: UUID,
    payload: ChangeRequestRejectRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*APPROVAL_ROLES)),
) -> dict:
    result = review_change_request(db, request_id, approve=False, comment=payload.comment, reviewer=user)
    db.commit()
    return result


@router.post("/{request_id}/cancel", summary="撤销变更单（DRAFT/PENDING → CANCELLED）")
def cancel_api(
    request_id: UUID,
    payload: ChangeRequestCancelRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*CHANGE_REQUEST_ROLES)),
) -> dict:
    result = cancel_change_request(db, request_id, reason=payload.reason, operator=user)
    db.commit()
    return result


@router.post("/{request_id}/implement", summary="实施变更（APPROVED → IMPLEMENTED）")
def implement_api(
    request_id: UUID,
    payload: ChangeRequestImplementRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = implement_change_request(db, request_id, note=payload.note, operator=user)
    db.commit()
    return result
