"""巡检服务：计划维护、任务实例化、现场结果提交与异常转工单。

安全边界：只登记现场巡检结果，不提供任何设备控制或自动执行入口。
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    INSPECTION_TASK_TRANSITIONS,
    Asset,
    InspectionItem,
    InspectionPlan,
    InspectionTask,
    Site,
    WorkOrder,
)
from app.schemas.inspection import (
    InspectionCancel,
    InspectionComplete,
    InspectionPlanCreate,
    InspectionPlanUpdate,
    InspectionStart,
    InspectionTaskCreate,
)
from app.schemas.itsm import WorkOrderCreate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit
from app.services.itsm.work_orders import create_work_order


def _plan_payload(
    plan: InspectionPlan, *, site: Site | None = None, asset: Asset | None = None
) -> dict[str, Any]:
    return {
        "id": str(plan.id),
        "code": plan.code,
        "name": plan.name,
        "description": plan.description,
        "scope_type": plan.scope_type,
        "site_id": str(plan.site_id) if plan.site_id else None,
        "site_code": site.code if site else None,
        "site_name": site.name if site else None,
        "asset_id": str(plan.asset_id) if plan.asset_id else None,
        "asset_no": asset.asset_no if asset else None,
        "asset_name": asset.name if asset else None,
        "interval_days": plan.interval_days,
        "checklist": plan.checklist or [],
        "enabled": plan.enabled,
        "created_at": iso(plan.created_at),
        "updated_at": iso(plan.updated_at),
    }


def _item_payload(item: InspectionItem) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "item_key": item.item_key,
        "label": item.label,
        "sort_order": item.sort_order,
        "required": item.required,
        "result": item.result,
        "remark": item.remark,
    }


def _task_payload(
    task: InspectionTask,
    *,
    plan: InspectionPlan | None = None,
    site: Site | None = None,
    asset: Asset | None = None,
    work_order: WorkOrder | None = None,
) -> dict[str, Any]:
    return {
        "id": str(task.id),
        "code": task.code,
        "plan_id": str(task.plan_id) if task.plan_id else None,
        "plan_code": plan.code if plan else None,
        "plan_name": plan.name if plan else None,
        "title": task.title,
        "description": task.description,
        "site_id": str(task.site_id) if task.site_id else None,
        "site_code": site.code if site else None,
        "site_name": site.name if site else None,
        "asset_id": str(task.asset_id) if task.asset_id else None,
        "asset_no": asset.asset_no if asset else None,
        "asset_name": asset.name if asset else None,
        "assignee": task.assignee,
        "status": task.status,
        "result": task.result,
        "due_at": iso(task.due_at),
        "started_at": iso(task.started_at),
        "completed_at": iso(task.completed_at),
        "summary": task.summary,
        "work_order_id": str(task.work_order_id) if task.work_order_id else None,
        "work_order_code": work_order.code if work_order else None,
        "created_by": task.created_by,
        "created_at": iso(task.created_at),
        "updated_at": iso(task.updated_at),
    }


def get_plan_or_404(db: Session, plan_id: uuid.UUID) -> InspectionPlan:
    plan = db.get(InspectionPlan, plan_id)
    if plan is None:
        raise NotFoundError("巡检计划不存在", details={"plan_id": str(plan_id)})
    return plan


def get_task_or_404(db: Session, task_id: uuid.UUID) -> InspectionTask:
    task = db.get(InspectionTask, task_id)
    if task is None:
        raise NotFoundError("巡检任务不存在", details={"task_id": str(task_id)})
    return task


def _generate_code(db: Session, *, prefix: str, model: Any, field: Any) -> str:
    for _ in range(5):
        code = f"{prefix}-{datetime.now(UTC):%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
        if db.scalar(select(model.id).where(field == code)) is None:
            return code
    raise ConflictError("巡检编码生成冲突，请重试")


def get_plan_detail(db: Session, plan: InspectionPlan) -> dict[str, Any]:
    site = db.get(Site, plan.site_id) if plan.site_id else None
    asset = db.get(Asset, plan.asset_id) if plan.asset_id else None
    return _plan_payload(plan, site=site, asset=asset)


def list_plans(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    enabled: bool | None = None,
    scope_type: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(InspectionPlan.code.ilike(pattern), InspectionPlan.name.ilike(pattern)))
    if enabled is not None:
        filters.append(InspectionPlan.enabled.is_(enabled))
    if scope_type:
        filters.append(InspectionPlan.scope_type == scope_type)

    base = (
        select(InspectionPlan, Site, Asset)
        .outerjoin(Site, InspectionPlan.site_id == Site.id)
        .outerjoin(Asset, InspectionPlan.asset_id == Asset.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(InspectionPlan.created_at.desc()).offset(params.offset).limit(params.limit)
    ).all()
    items = [_plan_payload(plan, site=site, asset=asset) for plan, site, asset in rows]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def create_plan(db: Session, payload: InspectionPlanCreate, *, operator: str | None = None) -> dict[str, Any]:
    if payload.code:
        if db.scalar(select(InspectionPlan.id).where(InspectionPlan.code == payload.code)) is not None:
            raise ConflictError("巡检计划编码已存在", details={"code": payload.code})
        code = payload.code
    else:
        code = _generate_code(db, prefix="PLAN", model=InspectionPlan, field=InspectionPlan.code)
    ensure_exists(db, Site, payload.site_id, "站点不存在", "site_id")
    ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")

    plan = InspectionPlan(
        code=code,
        name=payload.name,
        description=payload.description,
        scope_type=payload.scope_type,
        site_id=payload.site_id,
        asset_id=payload.asset_id,
        interval_days=payload.interval_days,
        checklist=[item.model_dump() for item in payload.checklist],
        enabled=payload.enabled,
    )
    db.add(plan)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="inspection.plan",
        business_id=str(plan.id),
        new_value={"code": plan.code, "name": plan.name, "enabled": plan.enabled},
        reason="新建巡检计划",
    )
    return get_plan_detail(db, plan)


def update_plan(
    db: Session,
    plan_id: uuid.UUID,
    payload: InspectionPlanUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    plan = get_plan_or_404(db, plan_id)
    fields = payload.model_fields_set
    if not fields:
        raise ValidationAppError("未提供任何需要更新的字段")
    if payload.site_id is not None:
        ensure_exists(db, Site, payload.site_id, "站点不存在", "site_id")
    if payload.asset_id is not None:
        ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    for name in fields:
        value = getattr(payload, name)
        if name in {"name", "interval_days", "checklist", "enabled"} and value is None:
            raise ValidationAppError(f"字段 {name} 不能为空", details={"field": name})
        if name == "checklist":
            value = [item.model_dump() for item in value]
        old_value[name] = getattr(plan, name)
        setattr(plan, name, value)
        new_value[name] = value
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="inspection.plan",
        business_id=str(plan.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新巡检计划",
    )
    return get_plan_detail(db, plan)


def list_tasks(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    assignee: str | None = None,
    plan_id: uuid.UUID | None = None,
    site_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                InspectionTask.code.ilike(pattern),
                InspectionTask.title.ilike(pattern),
                InspectionTask.assignee.ilike(pattern),
            )
        )
    if status:
        filters.append(InspectionTask.status == status)
    if assignee:
        filters.append(InspectionTask.assignee == assignee)
    if plan_id is not None:
        filters.append(InspectionTask.plan_id == plan_id)
    if site_id is not None:
        filters.append(InspectionTask.site_id == site_id)
    if asset_id is not None:
        filters.append(InspectionTask.asset_id == asset_id)

    base = (
        select(InspectionTask, InspectionPlan, Site, Asset, WorkOrder)
        .outerjoin(InspectionPlan, InspectionTask.plan_id == InspectionPlan.id)
        .outerjoin(Site, InspectionTask.site_id == Site.id)
        .outerjoin(Asset, InspectionTask.asset_id == Asset.id)
        .outerjoin(WorkOrder, InspectionTask.work_order_id == WorkOrder.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(InspectionTask.created_at.desc()).offset(params.offset).limit(params.limit)
    ).all()
    items = [
        _task_payload(task, plan=plan, site=site, asset=asset, work_order=work_order)
        for task, plan, site, asset, work_order in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def get_task_detail(db: Session, task: InspectionTask) -> dict[str, Any]:
    plan = db.get(InspectionPlan, task.plan_id) if task.plan_id else None
    site = db.get(Site, task.site_id) if task.site_id else None
    asset = db.get(Asset, task.asset_id) if task.asset_id else None
    work_order = db.get(WorkOrder, task.work_order_id) if task.work_order_id else None
    items = db.scalars(
        select(InspectionItem)
        .where(InspectionItem.task_id == task.id)
        .order_by(InspectionItem.sort_order, InspectionItem.item_key)
    ).all()
    return {
        **_task_payload(task, plan=plan, site=site, asset=asset, work_order=work_order),
        "items": [_item_payload(item) for item in items],
    }


def create_task(db: Session, payload: InspectionTaskCreate, *, operator: str | None = None) -> dict[str, Any]:
    plan = get_plan_or_404(db, payload.plan_id)
    if not plan.enabled:
        raise ConflictError("巡检计划已停用", details={"plan_id": str(plan.id)})

    task = InspectionTask(
        code=_generate_code(db, prefix="INS", model=InspectionTask, field=InspectionTask.code),
        plan_id=plan.id,
        title=payload.title or f"{plan.name}-{datetime.now(UTC):%Y-%m-%d}",
        description=payload.description or plan.description,
        site_id=plan.site_id,
        asset_id=plan.asset_id,
        assignee=payload.assignee,
        status="PLANNED",
        due_at=payload.due_at,
        created_by=operator,
    )
    db.add(task)
    db.flush()
    for position, entry in enumerate(plan.checklist or []):
        db.add(
            InspectionItem(
                task_id=task.id,
                item_key=str(entry.get("key")),
                label=str(entry.get("label")),
                sort_order=position * 10,
                required=bool(entry.get("required", True)),
                result="PENDING",
            )
        )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="inspection.task",
        business_id=str(task.id),
        new_value={"code": task.code, "title": task.title, "plan_id": str(plan.id)},
        reason="创建巡检任务",
    )
    return get_task_detail(db, task)


def start_task(
    db: Session,
    task_id: uuid.UUID,
    payload: InspectionStart,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    task = get_task_or_404(db, task_id)
    if task.status != "PLANNED":
        raise ValidationAppError(
            "仅待开始的巡检任务可以开始",
            details={"status": task.status},
        )
    if payload.assignee:
        task.assignee = payload.assignee
    task.status = "IN_PROGRESS"
    task.started_at = datetime.now(UTC)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="inspection.task",
        business_id=str(task.id),
        old_value={"status": "PLANNED"},
        new_value={"status": "IN_PROGRESS", "assignee": task.assignee},
        reason="开始巡检",
    )
    return get_task_detail(db, task)


def complete_task(
    db: Session,
    task_id: uuid.UUID,
    payload: InspectionComplete,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    task = get_task_or_404(db, task_id)
    if task.status != "IN_PROGRESS":
        raise ValidationAppError("仅进行中的巡检任务可以提交", details={"status": task.status})
    items = db.scalars(select(InspectionItem).where(InspectionItem.task_id == task.id)).all()
    if not items:
        raise ValidationAppError("巡检任务没有检查项")

    by_key = {item.item_key: item for item in items}
    provided = {entry.item_key: entry for entry in payload.items}
    unknown = sorted(set(provided) - set(by_key))
    if unknown:
        raise ValidationAppError("提交了不存在的检查项", details={"unknown_items": unknown})
    missing = [item.item_key for item in items if item.required and item.item_key not in provided]
    if missing:
        raise ValidationAppError("必填检查项尚未判定", details={"missing_items": missing})

    for item in items:
        entry = provided.get(item.item_key)
        if entry is None:
            item.result = "SKIPPED"
            continue
        item.result = entry.result
        item.remark = entry.remark
    db.flush()

    abnormal_items = [item for item in items if item.result == "ABNORMAL"]
    has_abnormal = bool(abnormal_items)
    if payload.create_work_order and not has_abnormal:
        raise ValidationAppError("无异常检查项，无需转工单")

    work_order_id: uuid.UUID | None = None
    work_order_code: str | None = None
    if payload.create_work_order:
        abnormal_text = "；".join(f"{item.label}：{item.remark or '异常'}" for item in abnormal_items)
        description = (
            f"{payload.summary}\n异常项：{abnormal_text}" if payload.summary else f"巡检异常：{abnormal_text}"
        )
        created = create_work_order(
            db,
            WorkOrderCreate(
                asset_id=task.asset_id,
                work_order_type="INSPECTION",
                title=payload.work_order_title or f"巡检异常：{task.title}",
                description=description[:1000],
                priority=payload.priority,
                assignee=task.assignee,
            ),
            operator=operator,
        )
        work_order_id = uuid.UUID(created["id"])
        work_order_code = created["code"]
        task.work_order_id = work_order_id

    task.status = "COMPLETED"
    task.result = "ABNORMAL" if has_abnormal else "NORMAL"
    task.completed_at = datetime.now(UTC)
    task.summary = payload.summary
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="inspection.task",
        business_id=str(task.id),
        old_value={"status": "IN_PROGRESS"},
        new_value={
            "status": "COMPLETED",
            "result": task.result,
            "work_order_id": str(work_order_id) if work_order_id else None,
            "work_order_code": work_order_code,
        },
        reason="提交巡检结果",
    )
    return get_task_detail(db, task)


def cancel_task(
    db: Session,
    task_id: uuid.UUID,
    payload: InspectionCancel,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    task = get_task_or_404(db, task_id)
    current = task.status
    if "CANCELLED" not in INSPECTION_TASK_TRANSITIONS.get(current, frozenset()):
        raise ValidationAppError(
            "当前状态不允许取消巡检",
            details={"status": current},
        )
    task.status = "CANCELLED"
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="inspection.task",
        business_id=str(task.id),
        old_value={"status": current},
        new_value={"status": "CANCELLED"},
        reason=payload.reason or "取消巡检",
    )
    return get_task_detail(db, task)


def task_summary(db: Session) -> dict[str, Any]:
    by_status = {
        status: count
        for status, count in db.execute(
            select(InspectionTask.status, func.count(InspectionTask.id)).group_by(InspectionTask.status)
        ).all()
    }
    overdue = (
        db.scalar(
            select(func.count(InspectionTask.id)).where(
                InspectionTask.due_at.is_not(None),
                InspectionTask.due_at < datetime.now(UTC),
                InspectionTask.status.in_(("PLANNED", "IN_PROGRESS")),
            )
        )
        or 0
    )
    return {
        "total": db.scalar(select(func.count(InspectionTask.id))) or 0,
        "by_status": by_status,
        "abnormal": db.scalar(
            select(func.count(InspectionTask.id)).where(InspectionTask.result == "ABNORMAL")
        )
        or 0,
        "pending": by_status.get("PLANNED", 0) + by_status.get("IN_PROGRESS", 0),
        "overdue": overdue,
    }
