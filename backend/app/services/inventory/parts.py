"""备件目录：备件档案、总库存与缺货标记。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import SparePart, StockItem
from app.schemas.inventory import PartCreate, PartUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _total_stock_subquery():
    return (
        select(func.coalesce(func.sum(StockItem.quantity), 0))
        .where(StockItem.part_id == SparePart.id)
        .correlate(SparePart)
        .scalar_subquery()
    )


def _payload(part: SparePart, total_quantity: int) -> dict[str, Any]:
    return {
        "id": str(part.id),
        "code": part.code,
        "name": part.name,
        "category": part.category,
        "specification": part.specification,
        "unit": part.unit,
        "min_stock": part.min_stock,
        "total_quantity": total_quantity,
        "low_stock": total_quantity < part.min_stock,
        "status": part.status,
        "description": part.description,
        "created_at": iso(part.created_at),
        "updated_at": iso(part.updated_at),
    }


def get_part_or_404(db: Session, part_id: uuid.UUID) -> SparePart:
    part = db.get(SparePart, part_id)
    if part is None:
        raise NotFoundError("备件不存在", details={"part_id": str(part_id)})
    return part


def get_part_detail(db: Session, part_id: uuid.UUID) -> dict[str, Any]:
    part = get_part_or_404(db, part_id)
    total_quantity = (
        db.scalar(
            select(func.coalesce(func.sum(StockItem.quantity), 0)).where(
                StockItem.part_id == part.id
            )
        )
        or 0
    )
    return _payload(part, total_quantity)


def list_parts(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    category: str | None = None,
    status: str | None = None,
    low_stock: bool | None = None,
) -> Page:
    quantity = _total_stock_subquery()
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                SparePart.code.ilike(pattern),
                SparePart.name.ilike(pattern),
                SparePart.specification.ilike(pattern),
            )
        )
    if category:
        filters.append(SparePart.category == category)
    if status:
        filters.append(SparePart.status == status)
    if low_stock is True:
        filters.append(quantity < SparePart.min_stock)
    elif low_stock is False:
        filters.append(quantity >= SparePart.min_stock)

    total = db.scalar(select(func.count(SparePart.id)).where(*filters)) or 0
    rows = db.execute(
        select(SparePart, quantity)
        .where(*filters)
        .order_by(SparePart.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [_payload(part, total_quantity or 0) for part, total_quantity in rows]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def create_part(db: Session, payload: PartCreate, *, operator: str | None = None) -> dict[str, Any]:
    if db.scalar(select(SparePart.id).where(SparePart.code == payload.code)):
        raise ConflictError("备件编码已存在", details={"code": payload.code})
    part = SparePart(**payload.model_dump())
    db.add(part)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="inventory.spare_part",
        business_id=str(part.id),
        new_value={"code": part.code, "name": part.name, "category": part.category},
        reason="新建备件",
    )
    return get_part_detail(db, part.id)


def update_part(
    db: Session, part_id: uuid.UUID, payload: PartUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    part = get_part_or_404(db, part_id)
    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(
        part,
        payload,
        required={"name", "category", "unit", "min_stock", "status"},
        old_value=old_value,
        new_value=new_value,
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="inventory.spare_part",
        business_id=str(part.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新备件",
    )
    return get_part_detail(db, part.id)


def part_options(db: Session) -> list[dict[str, Any]]:
    parts = db.scalars(
        select(SparePart).where(SparePart.status == "ACTIVE").order_by(SparePart.code)
    ).all()
    return [
        {
            "id": str(part.id),
            "code": part.code,
            "name": part.name,
            "unit": part.unit,
        }
        for part in parts
    ]
