"""设备分类与型号维护。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import Asset, AssetCategory, DeviceModel
from app.schemas.asset_master import (
    AssetCategoryCreate,
    AssetCategoryUpdate,
    DeviceModelCreate,
    DeviceModelUpdate,
)
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _category_payload(category: AssetCategory, asset_count: int = 0, model_count: int = 0) -> dict[str, Any]:
    return {
        "id": str(category.id),
        "code": category.code,
        "name": category.name,
        "parent_id": str(category.parent_id) if category.parent_id else None,
        "description": category.description,
        "asset_count": asset_count,
        "model_count": model_count,
        "created_at": iso(category.created_at),
        "updated_at": iso(category.updated_at),
    }


def _model_payload(model: DeviceModel, category_name: str | None, asset_count: int = 0) -> dict[str, Any]:
    return {
        "id": str(model.id),
        "vendor": model.vendor,
        "model": model.model,
        "category_id": str(model.category_id) if model.category_id else None,
        "category_name": category_name,
        "description": model.description,
        "asset_count": asset_count,
        "created_at": iso(model.created_at),
        "updated_at": iso(model.updated_at),
    }


def list_asset_categories(db: Session, *, params: PageParams, keyword: str | None = None) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(AssetCategory.code.ilike(pattern), AssetCategory.name.ilike(pattern)))

    total = db.scalar(select(func.count(AssetCategory.id)).where(*filters)) or 0
    model_count = (
        select(func.count(DeviceModel.id))
        .where(DeviceModel.category_id == AssetCategory.id)
        .correlate(AssetCategory)
        .scalar_subquery()
    )
    asset_count = (
        select(func.count(Asset.id))
        .where(Asset.category_id == AssetCategory.id)
        .correlate(AssetCategory)
        .scalar_subquery()
    )
    rows = db.execute(
        select(AssetCategory, model_count.label("model_count"), asset_count.label("asset_count"))
        .where(*filters)
        .order_by(AssetCategory.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[
            _category_payload(category, int(assets or 0), int(models or 0))
            for category, models, assets in rows
        ],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def create_asset_category(
    db: Session, payload: AssetCategoryCreate, *, operator: str | None = None
) -> dict[str, Any]:
    if db.scalar(select(AssetCategory.id).where(AssetCategory.code == payload.code)) is not None:
        raise ConflictError("分类编码已存在", details={"code": payload.code})
    ensure_exists(db, AssetCategory, payload.parent_id, "上级分类不存在", "parent_id")

    category = AssetCategory(
        code=payload.code,
        name=payload.name,
        parent_id=payload.parent_id,
        description=payload.description,
    )
    db.add(category)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="asset.category",
        business_id=str(category.id),
        new_value={"code": category.code, "name": category.name},
        reason="新建设备分类",
    )
    return _category_payload(category)


def update_asset_category(
    db: Session,
    category_id: uuid.UUID,
    payload: AssetCategoryUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    category = db.get(AssetCategory, category_id)
    if category is None:
        raise NotFoundError("设备分类不存在", details={"category_id": str(category_id)})
    if payload.parent_id is not None:
        if payload.parent_id == category_id:
            raise ValidationAppError("分类不能将自身设为上级")
        ensure_exists(db, AssetCategory, payload.parent_id, "上级分类不存在", "parent_id")

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(category, payload, required={"name"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="asset.category",
        business_id=str(category.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新设备分类",
    )
    return _category_payload(category)


def list_device_models(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    category_id: uuid.UUID | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(DeviceModel.vendor.ilike(pattern), DeviceModel.model.ilike(pattern)))
    if category_id is not None:
        filters.append(DeviceModel.category_id == category_id)

    total = db.scalar(select(func.count(DeviceModel.id)).where(*filters)) or 0
    asset_count = (
        select(func.count(Asset.id))
        .where(Asset.model_id == DeviceModel.id)
        .correlate(DeviceModel)
        .scalar_subquery()
    )
    rows = db.execute(
        select(DeviceModel, AssetCategory.name, asset_count.label("asset_count"))
        .outerjoin(AssetCategory, DeviceModel.category_id == AssetCategory.id)
        .where(*filters)
        .order_by(DeviceModel.vendor, DeviceModel.model)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[
            _model_payload(model, category_name, int(assets or 0)) for model, category_name, assets in rows
        ],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def create_device_model(
    db: Session, payload: DeviceModelCreate, *, operator: str | None = None
) -> dict[str, Any]:
    exists = db.scalar(
        select(DeviceModel.id).where(DeviceModel.vendor == payload.vendor, DeviceModel.model == payload.model)
    )
    if exists is not None:
        raise ConflictError("该厂商型号已存在", details={"vendor": payload.vendor, "model": payload.model})
    ensure_exists(db, AssetCategory, payload.category_id, "设备分类不存在", "category_id")

    model = DeviceModel(
        vendor=payload.vendor,
        model=payload.model,
        category_id=payload.category_id,
        description=payload.description,
    )
    db.add(model)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="asset.device_model",
        business_id=str(model.id),
        new_value={"vendor": model.vendor, "model": model.model},
        reason="新建设备型号",
    )
    category_name = None
    if model.category_id:
        category = db.get(AssetCategory, model.category_id)
        category_name = category.name if category else None
    return _model_payload(model, category_name)


def update_device_model(
    db: Session,
    model_id: uuid.UUID,
    payload: DeviceModelUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    model = db.get(DeviceModel, model_id)
    if model is None:
        raise NotFoundError("设备型号不存在", details={"model_id": str(model_id)})
    ensure_exists(db, AssetCategory, payload.category_id, "设备分类不存在", "category_id")

    vendor = payload.vendor if payload.vendor is not None else model.vendor
    name = payload.model if payload.model is not None else model.model
    if vendor != model.vendor or name != model.model:
        exists = db.scalar(
            select(DeviceModel.id).where(
                DeviceModel.vendor == vendor, DeviceModel.model == name, DeviceModel.id != model_id
            )
        )
        if exists is not None:
            raise ConflictError("该厂商型号已存在", details={"vendor": vendor, "model": name})

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(model, payload, required={"vendor", "model"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="asset.device_model",
        business_id=str(model.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新设备型号",
    )
    category_name = None
    if model.category_id:
        category = db.get(AssetCategory, model.category_id)
        category_name = category.name if category else None
    return _model_payload(model, category_name)


def category_options(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(
        select(AssetCategory.id, AssetCategory.code, AssetCategory.name).order_by(AssetCategory.code)
    ).all()
    return [{"id": str(row.id), "code": row.code, "name": row.name} for row in rows]


def model_options(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(
        select(DeviceModel.id, DeviceModel.vendor, DeviceModel.model, DeviceModel.category_id).order_by(
            DeviceModel.vendor, DeviceModel.model
        )
    ).all()
    return [
        {
            "id": str(row.id),
            "vendor": row.vendor,
            "model": row.model,
            "category_id": str(row.category_id) if row.category_id else None,
        }
        for row in rows
    ]
