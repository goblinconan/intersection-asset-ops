"""备件仓库：仓库档案与库存规模统计。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import Site, StockItem, Warehouse
from app.schemas.inventory import WarehouseCreate, WarehouseUpdate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _payload(warehouse: Warehouse, *, site: Site | None = None) -> dict[str, Any]:
    return {
        "id": str(warehouse.id),
        "code": warehouse.code,
        "name": warehouse.name,
        "site_id": str(warehouse.site_id) if warehouse.site_id else None,
        "site_name": site.name if site else None,
        "manager": warehouse.manager,
        "status": warehouse.status,
        "description": warehouse.description,
        "created_at": iso(warehouse.created_at),
        "updated_at": iso(warehouse.updated_at),
    }


def get_warehouse_or_404(db: Session, warehouse_id: uuid.UUID) -> Warehouse:
    warehouse = db.get(Warehouse, warehouse_id)
    if warehouse is None:
        raise NotFoundError("仓库不存在", details={"warehouse_id": str(warehouse_id)})
    return warehouse


def get_warehouse_detail(db: Session, warehouse_id: uuid.UUID) -> dict[str, Any]:
    warehouse = get_warehouse_or_404(db, warehouse_id)
    site = db.get(Site, warehouse.site_id) if warehouse.site_id else None
    stats = db.execute(
        select(func.count(StockItem.id), func.coalesce(func.sum(StockItem.quantity), 0)).where(
            StockItem.warehouse_id == warehouse.id
        )
    ).one()
    return {
        **_payload(warehouse, site=site),
        "item_count": stats[0] or 0,
        "total_quantity": stats[1] or 0,
    }


def list_warehouses(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    site_id: uuid.UUID | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(Warehouse.code.ilike(pattern), Warehouse.name.ilike(pattern)))
    if status:
        filters.append(Warehouse.status == status)
    if site_id is not None:
        filters.append(Warehouse.site_id == site_id)

    total = db.scalar(select(func.count(Warehouse.id)).where(*filters)) or 0
    item_count = (
        select(func.count(StockItem.id))
        .where(StockItem.warehouse_id == Warehouse.id)
        .correlate(Warehouse)
        .scalar_subquery()
    )
    quantity = (
        select(func.coalesce(func.sum(StockItem.quantity), 0))
        .where(StockItem.warehouse_id == Warehouse.id)
        .correlate(Warehouse)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Warehouse, Site, item_count, quantity)
        .outerjoin(Site, Warehouse.site_id == Site.id)
        .where(*filters)
        .order_by(Warehouse.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        {
            **_payload(warehouse, site=site),
            "item_count": count or 0,
            "total_quantity": total_quantity or 0,
        }
        for warehouse, site, count, total_quantity in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def create_warehouse(
    db: Session, payload: WarehouseCreate, *, operator: str | None = None
) -> dict[str, Any]:
    if db.scalar(select(Warehouse.id).where(Warehouse.code == payload.code)):
        raise ConflictError("仓库编码已存在", details={"code": payload.code})
    ensure_exists(db, Site, payload.site_id, "站点不存在", "site_id")
    warehouse = Warehouse(**payload.model_dump())
    db.add(warehouse)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="inventory.warehouse",
        business_id=str(warehouse.id),
        new_value={"code": warehouse.code, "name": warehouse.name},
        reason="新建备件仓库",
    )
    return get_warehouse_detail(db, warehouse.id)


def update_warehouse(
    db: Session,
    warehouse_id: uuid.UUID,
    payload: WarehouseUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    warehouse = get_warehouse_or_404(db, warehouse_id)
    ensure_exists(db, Site, payload.site_id, "站点不存在", "site_id")
    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(warehouse, payload, required={"name", "status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="inventory.warehouse",
        business_id=str(warehouse.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新备件仓库",
    )
    return get_warehouse_detail(db, warehouse.id)


def warehouse_options(db: Session) -> list[dict[str, Any]]:
    warehouses = db.scalars(
        select(Warehouse).where(Warehouse.status == "ACTIVE").order_by(Warehouse.code)
    ).all()
    return [
        {"id": str(warehouse.id), "code": warehouse.code, "name": warehouse.name}
        for warehouse in warehouses
    ]
