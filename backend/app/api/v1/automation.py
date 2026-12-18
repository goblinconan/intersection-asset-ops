"""自动化接口：模板维护、执行申请、审批与执行登记。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import (
    APPROVAL_ROLES,
    CHANGE_REQUEST_ROLES,
    OPERATION_ROLES,
    PLANNING_ROLES,
    UserContext,
)
from app.db import get_db
from app.schemas.automation import (
    ExecutionCreate,
    ExecutionDecision,
    ExecutionFinish,
    TemplateCreate,
    TemplateUpdate,
)
from app.schemas.pagination import PageParams
from app.services.automation.executions import (
    approve_execution,
    cancel_execution,
    create_execution,
    execution_summary,
    finish_execution,
    get_execution_detail,
    list_executions,
    reject_execution,
    start_execution,
)
from app.services.automation.templates import (
    create_template,
    get_template_detail,
    list_templates,
    template_options,
    update_template,
)

router = APIRouter(prefix="/automation", tags=["automation"])

ActionType = Literal["CONFIG_PUSH", "SCRIPT", "PATCH_UPGRADE", "HEALTH_CHECK"]
RiskLevel = Literal["LOW", "MEDIUM", "HIGH"]
TemplateStatus = Literal["ACTIVE", "DISABLED"]
ExecutionStatus = Literal[
    "PENDING_APPROVAL", "APPROVED", "REJECTED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"
]


# ===== 模板 =====
@router.get("/templates", summary="自动化模板列表（分页）")
def list_templates_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: TemplateStatus | None = Query(default=None),
    action_type: ActionType | None = Query(default=None),
    risk_level: RiskLevel | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_templates(
        db,
        params=params,
        keyword=keyword,
        status=status,
        action_type=action_type,
        risk_level=risk_level,
    ).as_dict()


@router.post("/templates", status_code=201, summary="新建自动化模板")
def create_template_api(
    payload: TemplateCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_template(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/templates/options", summary="自动化模板下拉选项")
def template_options_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return template_options(db)


@router.get("/templates/{template_id}", summary="自动化模板详情")
def template_detail_api(
    template_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_template_detail(db, template_id)


@router.patch("/templates/{template_id}", summary="更新自动化模板")
def update_template_api(
    template_id: UUID,
    payload: TemplateUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_template(db, template_id, payload, operator=user.username)
    db.commit()
    return result


# ===== 执行申请 =====
@router.get("/executions", summary="自动化执行列表（分页）")
def list_executions_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: ExecutionStatus | None = Query(default=None),
    template_id: UUID | None = Query(default=None),
    asset_id: UUID | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_executions(
        db,
        params=params,
        keyword=keyword,
        status=status,
        template_id=template_id,
        asset_id=asset_id,
    ).as_dict()


@router.post("/executions", status_code=201, summary="提交自动化执行申请")
def create_execution_api(
    payload: ExecutionCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*CHANGE_REQUEST_ROLES)),
) -> dict:
    result = create_execution(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/executions/summary", summary="自动化执行统计")
def execution_summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return execution_summary(db)


@router.get("/executions/{execution_id}", summary="自动化执行详情")
def execution_detail_api(
    execution_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_execution_detail(db, execution_id)


@router.post("/executions/{execution_id}/approve", summary="审批通过")
def approve_execution_api(
    execution_id: UUID,
    payload: ExecutionDecision | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*APPROVAL_ROLES)),
) -> dict:
    result = approve_execution(db, execution_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/executions/{execution_id}/reject", summary="审批驳回")
def reject_execution_api(
    execution_id: UUID,
    payload: ExecutionDecision | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*APPROVAL_ROLES)),
) -> dict:
    result = reject_execution(db, execution_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/executions/{execution_id}/cancel", summary="取消执行申请")
def cancel_execution_api(
    execution_id: UUID,
    payload: ExecutionDecision | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*CHANGE_REQUEST_ROLES)),
) -> dict:
    result = cancel_execution(db, execution_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/executions/{execution_id}/start", summary="登记执行开始")
def start_execution_api(
    execution_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = start_execution(db, execution_id, operator=user.username)
    db.commit()
    return result


@router.post("/executions/{execution_id}/finish", summary="登记执行结果")
def finish_execution_api(
    execution_id: UUID,
    payload: ExecutionFinish,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = finish_execution(db, execution_id, payload, operator=user.username)
    db.commit()
    return result
