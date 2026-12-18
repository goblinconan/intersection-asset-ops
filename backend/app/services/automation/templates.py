"""自动化模板：动作编排配置的增查改。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import AutomationExecution, AutomationTemplate
from app.schemas.automation import TemplateCreate, TemplateUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(template: AutomationTemplate) -> dict[str, Any]:
    return {
        "id": str(template.id),
        "code": template.code,
        "name": template.name,
        "action_type": template.action_type,
        "risk_level": template.risk_level,
        "target_scope": template.target_scope,
        "content": template.content,
        "status": template.status,
        "description": template.description,
        "created_at": iso(template.created_at),
        "updated_at": iso(template.updated_at),
    }


def get_template_or_404(db: Session, template_id: uuid.UUID) -> AutomationTemplate:
    template = db.get(AutomationTemplate, template_id)
    if template is None:
        raise NotFoundError("自动化模板不存在", details={"template_id": str(template_id)})
    return template


def get_template_detail(db: Session, template_id: uuid.UUID) -> dict[str, Any]:
    template = get_template_or_404(db, template_id)
    execution_count = db.scalar(
        select(func.count(AutomationExecution.id)).where(
            AutomationExecution.template_id == template.id
        )
    ) or 0
    return {**_payload(template), "execution_count": execution_count}


def list_templates(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    action_type: str | None = None,
    risk_level: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                AutomationTemplate.code.ilike(pattern),
                AutomationTemplate.name.ilike(pattern),
                AutomationTemplate.target_scope.ilike(pattern),
            )
        )
    if status:
        filters.append(AutomationTemplate.status == status)
    if action_type:
        filters.append(AutomationTemplate.action_type == action_type)
    if risk_level:
        filters.append(AutomationTemplate.risk_level == risk_level)

    total = db.scalar(select(func.count(AutomationTemplate.id)).where(*filters)) or 0
    execution_count = (
        select(func.count(AutomationExecution.id))
        .where(AutomationExecution.template_id == AutomationTemplate.id)
        .correlate(AutomationTemplate)
        .scalar_subquery()
    )
    rows = db.execute(
        select(AutomationTemplate, execution_count)
        .where(*filters)
        .order_by(AutomationTemplate.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [{**_payload(template), "execution_count": count} for template, count in rows]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def create_template(
    db: Session, payload: TemplateCreate, *, operator: str | None = None
) -> dict[str, Any]:
    if db.scalar(select(AutomationTemplate.id).where(AutomationTemplate.code == payload.code)):
        raise ConflictError("自动化模板编码已存在", details={"code": payload.code})
    template = AutomationTemplate(**payload.model_dump())
    db.add(template)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="automation.template",
        business_id=str(template.id),
        new_value={"code": template.code, "action_type": template.action_type},
        reason="新建自动化模板",
    )
    return get_template_detail(db, template.id)


def update_template(
    db: Session,
    template_id: uuid.UUID,
    payload: TemplateUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    template = get_template_or_404(db, template_id)
    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(
        template, payload, required={"name", "risk_level", "status"}, old_value=old_value, new_value=new_value
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="automation.template",
        business_id=str(template.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新自动化模板",
    )
    return get_template_detail(db, template.id)


def template_options(db: Session) -> list[dict[str, Any]]:
    templates = db.scalars(
        select(AutomationTemplate)
        .where(AutomationTemplate.status == "ACTIVE")
        .order_by(AutomationTemplate.code)
    ).all()
    return [
        {
            "id": str(template.id),
            "code": template.code,
            "name": template.name,
            "action_type": template.action_type,
            "risk_level": template.risk_level,
        }
        for template in templates
    ]
