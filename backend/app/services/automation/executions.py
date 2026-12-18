"""自动化执行申请：提交、审批、登记执行与结果。"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    EXECUTION_TRANSITIONS,
    Asset,
    AutomationExecution,
    AutomationTemplate,
)
from app.schemas.automation import ExecutionCreate, ExecutionDecision, ExecutionFinish
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(
    execution: AutomationExecution,
    *,
    template: AutomationTemplate | None = None,
    asset: Asset | None = None,
) -> dict[str, Any]:
    return {
        "id": str(execution.id),
        "code": execution.code,
        "template_id": str(execution.template_id) if execution.template_id else None,
        "template_code": template.code if template else None,
        "template_name": template.name if template else None,
        "action_type": template.action_type if template else None,
        "risk_level": template.risk_level if template else None,
        "asset_id": str(execution.asset_id) if execution.asset_id else None,
        "asset_no": asset.asset_no if asset else None,
        "asset_name": asset.name if asset else None,
        "title": execution.title,
        "parameters": execution.parameters,
        "status": execution.status,
        "requested_by": execution.requested_by,
        "approved_by": execution.approved_by,
        "approved_at": iso(execution.approved_at),
        "executed_at": iso(execution.executed_at),
        "finished_at": iso(execution.finished_at),
        "result": execution.result,
        "created_at": iso(execution.created_at),
        "updated_at": iso(execution.updated_at),
    }


def get_execution_or_404(db: Session, execution_id: uuid.UUID) -> AutomationExecution:
    execution = db.get(AutomationExecution, execution_id)
    if execution is None:
        raise NotFoundError("自动化执行记录不存在", details={"execution_id": str(execution_id)})
    return execution


def get_execution_detail(db: Session, execution_id: uuid.UUID) -> dict[str, Any]:
    execution = get_execution_or_404(db, execution_id)
    template = db.get(AutomationTemplate, execution.template_id) if execution.template_id else None
    asset = db.get(Asset, execution.asset_id) if execution.asset_id else None
    return _payload(execution, template=template, asset=asset)


def list_executions(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    template_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                AutomationExecution.code.ilike(pattern),
                AutomationExecution.title.ilike(pattern),
                AutomationExecution.requested_by.ilike(pattern),
            )
        )
    if status:
        filters.append(AutomationExecution.status == status)
    if template_id is not None:
        filters.append(AutomationExecution.template_id == template_id)
    if asset_id is not None:
        filters.append(AutomationExecution.asset_id == asset_id)

    base = (
        select(AutomationExecution, AutomationTemplate, Asset)
        .outerjoin(AutomationTemplate, AutomationExecution.template_id == AutomationTemplate.id)
        .outerjoin(Asset, AutomationExecution.asset_id == Asset.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(AutomationExecution.created_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [_payload(execution, template=template, asset=asset) for execution, template, asset in rows]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def _generate_code(db: Session) -> str:
    """生成执行申请号：AE-日期-随机后缀。"""
    for _ in range(5):
        code = f"AE-{datetime.now(UTC):%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
        if db.scalar(select(AutomationExecution.id).where(AutomationExecution.code == code)) is None:
            return code
    raise ConflictError("执行申请号生成冲突，请重试")


def create_execution(
    db: Session, payload: ExecutionCreate, *, operator: str | None = None
) -> dict[str, Any]:
    template = None
    if payload.template_id is not None:
        ensure_exists(
            db, AutomationTemplate, payload.template_id, "自动化模板不存在", "template_id"
        )
        template = db.get(AutomationTemplate, payload.template_id)
        if template is not None and template.status != "ACTIVE":
            raise ValidationAppError(
                "已停用的模板不能发起执行", details={"template_id": str(template.id)}
            )
    ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")

    execution = AutomationExecution(
        code=_generate_code(db),
        template_id=payload.template_id,
        asset_id=payload.asset_id,
        title=payload.title,
        parameters=payload.parameters,
        status="PENDING_APPROVAL",
        requested_by=operator,
    )
    db.add(execution)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="automation.execution",
        business_id=str(execution.id),
        new_value={
            "code": execution.code,
            "template_id": str(execution.template_id) if execution.template_id else None,
            "status": execution.status,
        },
        reason="提交自动化执行申请",
    )
    return get_execution_detail(db, execution.id)


def _decide(
    db: Session,
    execution: AutomationExecution,
    target: str,
    note: str | None,
    operator: str | None,
) -> dict[str, Any]:
    current = execution.status
    if target not in EXECUTION_TRANSITIONS.get(current, frozenset()):
        raise ConflictError(
            "当前状态不允许该审批操作",
            details={"from": current, "to": target},
        )
    execution.status = target
    execution.approved_by = operator
    execution.approved_at = datetime.now(UTC)
    if target == "REJECTED" and note:
        execution.result = note
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="automation.execution",
        business_id=str(execution.id),
        old_value={"status": current},
        new_value={"status": target, "note": note},
        reason="自动化执行审批",
    )
    return get_execution_detail(db, execution.id)


def approve_execution(
    db: Session,
    execution_id: uuid.UUID,
    payload: ExecutionDecision | None = None,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    execution = get_execution_or_404(db, execution_id)
    return _decide(db, execution, "APPROVED", payload.note if payload else None, operator)


def reject_execution(
    db: Session,
    execution_id: uuid.UUID,
    payload: ExecutionDecision | None = None,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    execution = get_execution_or_404(db, execution_id)
    return _decide(db, execution, "REJECTED", payload.note if payload else None, operator)


def cancel_execution(
    db: Session,
    execution_id: uuid.UUID,
    payload: ExecutionDecision | None = None,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    execution = get_execution_or_404(db, execution_id)
    return _decide(db, execution, "CANCELLED", payload.note if payload else None, operator)


def start_execution(
    db: Session, execution_id: uuid.UUID, *, operator: str | None = None
) -> dict[str, Any]:
    execution = get_execution_or_404(db, execution_id)
    if execution.status != "APPROVED":
        raise ConflictError(
            "只有审批通过的执行可以开始", details={"status": execution.status}
        )
    execution.status = "RUNNING"
    execution.executed_at = datetime.now(UTC)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="automation.execution",
        business_id=str(execution.id),
        old_value={"status": "APPROVED"},
        new_value={"status": "RUNNING"},
        reason="登记自动化执行开始",
    )
    return get_execution_detail(db, execution.id)


def finish_execution(
    db: Session,
    execution_id: uuid.UUID,
    payload: ExecutionFinish,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    execution = get_execution_or_404(db, execution_id)
    if execution.status != "RUNNING":
        raise ConflictError(
            "只有执行中的记录可以登记结果", details={"status": execution.status}
        )
    if payload.status == "FAILED" and not payload.result:
        raise ValidationAppError("执行失败必须填写原因", details={"field": "result"})
    execution.status = payload.status
    execution.finished_at = datetime.now(UTC)
    if payload.result:
        execution.result = payload.result
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="automation.execution",
        business_id=str(execution.id),
        old_value={"status": "RUNNING"},
        new_value={"status": payload.status},
        reason="登记自动化执行结果",
    )
    return get_execution_detail(db, execution.id)


def execution_summary(db: Session) -> dict[str, Any]:
    by_status = {
        status: count
        for status, count in db.execute(
            select(AutomationExecution.status, func.count(AutomationExecution.id)).group_by(
                AutomationExecution.status
            )
        ).all()
    }
    return {
        "total": db.scalar(select(func.count(AutomationExecution.id))) or 0,
        "by_status": by_status,
        "pending_approval": by_status.get("PENDING_APPROVAL", 0),
    }
