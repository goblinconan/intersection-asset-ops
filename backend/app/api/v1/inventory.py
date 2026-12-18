"""库存接口：仓库、备件、库存查询、出入库与统计。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.inventory import (
    PartCreate,
    PartUpdate,
    StockAdjustCreate,
    StockMovementCreate,
    WarehouseCreate,
    WarehouseUpdate,
)
from app.schemas.pagination import PageParams
from app.services.inventory.parts import (
    create_part,
    get_part_detail,
    list_parts,
    part_options,
    update_part,
)
from app.services.inventory.stock import (
    adjust,
    inbound,
    inventory_summary,
    list_movements,
    list_stock_items,
    outbound,
)
from app.services.inventory.warehouses import (
    create_warehouse,
    get_warehouse_detail,
    list_warehouses,
    update_warehouse,
    warehouse_options,
)

router = APIRouter(prefix="/inventory", tags=["inventory"])

EntityStatus = Literal["ACTIVE", "DISABLED"]
MovementType = Literal["INBOUND", "OUTBOUND", "ADJUST"]


# ===== 仓库 =====
@router.get("/warehouses", summary="仓库列表（分页）")
def list_warehouses_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: EntityStatus | None = Query(default=None),
    site_id: UUID | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_warehouses(
        db, params=params, keyword=keyword, status=status, site_id=site_id
    ).as_dict()


@router.post("/warehouses", status_code=201, summary="新建仓库")
def create_warehouse_api(
    payload: WarehouseCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_warehouse(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/warehouses/options", summary="仓库下拉选项")
def warehouse_options_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return warehouse_options(db)


@router.get("/warehouses/{warehouse_id}", summary="仓库详情")
def warehouse_detail_api(
    warehouse_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_warehouse_detail(db, warehouse_id)


@router.patch("/warehouses/{warehouse_id}", summary="更新仓库")
def update_warehouse_api(
    warehouse_id: UUID,
    payload: WarehouseUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_warehouse(db, warehouse_id, payload, operator=user.username)
    db.commit()
    return result


# ===== 备件 =====
@router.get("/parts", summary="备件列表（分页，含总库存）")
def list_parts_api(
    keyword: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=50),
    status: EntityStatus | None = Query(default=None),
    low_stock: bool | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_parts(
        db,
        params=params,
        keyword=keyword,
        category=category,
        status=status,
        low_stock=low_stock,
    ).as_dict()


@router.post("/parts", status_code=201, summary="新建备件")
def create_part_api(
    payload: PartCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_part(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/parts/options", summary="备件下拉选项")
def part_options_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return part_options(db)


@router.get("/parts/{part_id}", summary="备件详情")
def part_detail_api(
    part_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_part_detail(db, part_id)


@router.patch("/parts/{part_id}", summary="更新备件")
def update_part_api(
    part_id: UUID,
    payload: PartUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_part(db, part_id, payload, operator=user.username)
    db.commit()
    return result


# ===== 库存与流水 =====
@router.get("/stock-items", summary="库存明细（分页）")
def list_stock_items_api(
    keyword: str | None = Query(default=None, max_length=100),
    warehouse_id: UUID | None = Query(default=None),
    part_id: UUID | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_stock_items(
        db, params=params, keyword=keyword, warehouse_id=warehouse_id, part_id=part_id
    ).as_dict()


@router.get("/movements", summary="出入库流水（分页）")
def list_movements_api(
    keyword: str | None = Query(default=None, max_length=100),
    part_id: UUID | None = Query(default=None),
    warehouse_id: UUID | None = Query(default=None),
    movement_type: MovementType | None = Query(default=None),
    work_order_id: UUID | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_movements(
        db,
        params=params,
        keyword=keyword,
        part_id=part_id,
        warehouse_id=warehouse_id,
        movement_type=movement_type,
        work_order_id=work_order_id,
    ).as_dict()


@router.post("/stock/inbound", status_code=201, summary="备件入库")
def inbound_api(
    payload: StockMovementCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = inbound(db, payload, operator=user.username)
    db.commit()
    return result


@router.post("/stock/outbound", status_code=201, summary="备件出库")
def outbound_api(
    payload: StockMovementCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = outbound(db, payload, operator=user.username)
    db.commit()
    return result


@router.post("/stock/adjust", status_code=201, summary="库存盘点调整")
def adjust_api(
    payload: StockAdjustCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = adjust(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/summary", summary="库存总览")
def inventory_summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return inventory_summary(db)
