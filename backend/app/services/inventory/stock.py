"""备件库存：库存查询、出入库与盘点调整。"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationAppError
from app.models import SparePart, StockItem, StockMovement, Warehouse, WorkOrder
from app.schemas.inventory import StockAdjustCreate, StockMovementCreate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _stock_payload(
    item: StockItem, *, part: SparePart | None = None, warehouse: Warehouse | None = None
) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "part_id": str(item.part_id),
        "part_code": part.code if part else None,
        "part_name": part.name if part else None,
        "unit": part.unit if part else None,
        "warehouse_id": str(item.warehouse_id),
        "warehouse_code": warehouse.code if warehouse else None,
        "warehouse_name": warehouse.name if warehouse else None,
        "quantity": item.quantity,
        "location": item.location,
        "updated_at": iso(item.updated_at),
    }


def _movement_payload(
    movement: StockMovement,
    *,
    part: SparePart | None = None,
    warehouse: Warehouse | None = None,
    work_order: WorkOrder | None = None,
) -> dict[str, Any]:
    return {
        "id": str(movement.id),
        "part_id": str(movement.part_id),
        "part_code": part.code if part else None,
        "part_name": part.name if part else None,
        "unit": part.unit if part else None,
        "warehouse_id": str(movement.warehouse_id),
        "warehouse_name": warehouse.name if warehouse else None,
        "movement_type": movement.movement_type,
        "quantity": movement.quantity,
        "before_quantity": movement.before_quantity,
        "after_quantity": movement.after_quantity,
        "work_order_id": str(movement.work_order_id) if movement.work_order_id else None,
        "work_order_code": work_order.code if work_order else None,
        "operator": movement.operator,
        "occurred_at": iso(movement.occurred_at),
        "remark": movement.remark,
        "created_at": iso(movement.created_at),
    }


def list_stock_items(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    warehouse_id: uuid.UUID | None = None,
    part_id: uuid.UUID | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                SparePart.code.ilike(pattern),
                SparePart.name.ilike(pattern),
                StockItem.location.ilike(pattern),
            )
        )
    if warehouse_id is not None:
        filters.append(StockItem.warehouse_id == warehouse_id)
    if part_id is not None:
        filters.append(StockItem.part_id == part_id)

    base = (
        select(StockItem, SparePart, Warehouse)
        .join(SparePart, StockItem.part_id == SparePart.id)
        .join(Warehouse, StockItem.warehouse_id == Warehouse.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(SparePart.code, Warehouse.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [_stock_payload(item, part=part, warehouse=warehouse) for item, part, warehouse in rows]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def list_movements(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    part_id: uuid.UUID | None = None,
    warehouse_id: uuid.UUID | None = None,
    movement_type: str | None = None,
    work_order_id: uuid.UUID | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(SparePart.code.ilike(pattern), SparePart.name.ilike(pattern)))
    if part_id is not None:
        filters.append(StockMovement.part_id == part_id)
    if warehouse_id is not None:
        filters.append(StockMovement.warehouse_id == warehouse_id)
    if movement_type:
        filters.append(StockMovement.movement_type == movement_type)
    if work_order_id is not None:
        filters.append(StockMovement.work_order_id == work_order_id)

    base = (
        select(StockMovement, SparePart, Warehouse, WorkOrder)
        .join(SparePart, StockMovement.part_id == SparePart.id)
        .join(Warehouse, StockMovement.warehouse_id == Warehouse.id)
        .outerjoin(WorkOrder, StockMovement.work_order_id == WorkOrder.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(StockMovement.occurred_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        _movement_payload(movement, part=part, warehouse=warehouse, work_order=work_order)
        for movement, part, warehouse, work_order in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def _apply_movement(
    db: Session,
    *,
    part_id: uuid.UUID,
    warehouse_id: uuid.UUID,
    movement_type: str,
    quantity: int,
    work_order_id: uuid.UUID | None,
    remark: str | None,
    operator: str | None,
) -> dict[str, Any]:
    ensure_exists(db, SparePart, part_id, "备件不存在", "part_id")
    ensure_exists(db, Warehouse, warehouse_id, "仓库不存在", "warehouse_id")
    ensure_exists(db, WorkOrder, work_order_id, "工单不存在", "work_order_id")

    warehouse = db.get(Warehouse, warehouse_id)
    if warehouse is not None and warehouse.status != "ACTIVE":
        raise ValidationAppError("已停用的仓库不能出入库", details={"warehouse_id": str(warehouse_id)})

    item = db.scalar(
        select(StockItem)
        .where(StockItem.part_id == part_id, StockItem.warehouse_id == warehouse_id)
        .with_for_update()
    )
    if item is None:
        item = StockItem(part_id=part_id, warehouse_id=warehouse_id, quantity=0)
        db.add(item)
        db.flush()

    before = item.quantity
    if movement_type == "INBOUND":
        after = before + quantity
        changed = quantity
    elif movement_type == "OUTBOUND":
        if quantity > before:
            raise ConflictError(
                "库存不足，无法出库",
                details={"available": before, "required": quantity},
            )
        after = before - quantity
        changed = quantity
    else:
        after = quantity
        changed = abs(after - before)
        if changed == 0:
            raise ConflictError(
                "盘点目标数量与当前库存一致", details={"quantity": before}
            )

    item.quantity = after
    movement = StockMovement(
        part_id=part_id,
        warehouse_id=warehouse_id,
        movement_type=movement_type,
        quantity=changed,
        before_quantity=before,
        after_quantity=after,
        work_order_id=work_order_id,
        operator=operator,
        occurred_at=datetime.now(UTC),
        remark=remark,
    )
    db.add(movement)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="inventory.stock_movement",
        business_id=str(movement.id),
        old_value={"quantity": before},
        new_value={"quantity": after, "movement_type": movement_type, "part_id": str(part_id)},
        reason={"INBOUND": "备件入库", "OUTBOUND": "备件出库", "ADJUST": "库存盘点调整"}[movement_type],
    )
    return _movement_payload(
        movement,
        part=db.get(SparePart, part_id),
        warehouse=warehouse,
        work_order=db.get(WorkOrder, work_order_id) if work_order_id else None,
    )


def inbound(db: Session, payload: StockMovementCreate, *, operator: str | None = None) -> dict[str, Any]:
    return _apply_movement(
        db,
        part_id=payload.part_id,
        warehouse_id=payload.warehouse_id,
        movement_type="INBOUND",
        quantity=payload.quantity,
        work_order_id=payload.work_order_id,
        remark=payload.remark,
        operator=operator,
    )


def outbound(db: Session, payload: StockMovementCreate, *, operator: str | None = None) -> dict[str, Any]:
    return _apply_movement(
        db,
        part_id=payload.part_id,
        warehouse_id=payload.warehouse_id,
        movement_type="OUTBOUND",
        quantity=payload.quantity,
        work_order_id=payload.work_order_id,
        remark=payload.remark,
        operator=operator,
    )


def adjust(db: Session, payload: StockAdjustCreate, *, operator: str | None = None) -> dict[str, Any]:
    return _apply_movement(
        db,
        part_id=payload.part_id,
        warehouse_id=payload.warehouse_id,
        movement_type="ADJUST",
        quantity=payload.quantity,
        work_order_id=None,
        remark=payload.remark,
        operator=operator,
    )


def inventory_summary(db: Session) -> dict[str, Any]:
    stock_sum = (
        select(
            StockItem.part_id.label("part_id"),
            func.coalesce(func.sum(StockItem.quantity), 0).label("total"),
        )
        .group_by(StockItem.part_id)
        .subquery()
    )
    low_stock = (
        db.scalar(
            select(func.count(SparePart.id))
            .outerjoin(stock_sum, SparePart.id == stock_sum.c.part_id)
            .where(
                SparePart.status == "ACTIVE",
                func.coalesce(stock_sum.c.total, 0) < SparePart.min_stock,
            )
        )
        or 0
    )
    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "parts": db.scalar(select(func.count(SparePart.id))) or 0,
        "warehouses": db.scalar(
            select(func.count(Warehouse.id)).where(Warehouse.status == "ACTIVE")
        )
        or 0,
        "total_quantity": db.scalar(select(func.coalesce(func.sum(StockItem.quantity), 0))) or 0,
        "low_stock": low_stock,
        "movements_today": db.scalar(
            select(func.count(StockMovement.id)).where(StockMovement.occurred_at >= today_start)
        )
        or 0,
    }
