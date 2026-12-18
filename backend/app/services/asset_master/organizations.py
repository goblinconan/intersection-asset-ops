"""组织与区域维护：列表、新建、更新与下拉选项。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import OrgOrganization, OrgRegion
from app.schemas.asset_master import (
    OrgOrganizationCreate,
    OrgOrganizationUpdate,
    OrgRegionCreate,
    OrgRegionUpdate,
)
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import apply_patch, ensure_exists
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _organization_payload(org: OrgOrganization) -> dict[str, Any]:
    return {
        "id": str(org.id),
        "code": org.code,
        "name": org.name,
        "parent_id": str(org.parent_id) if org.parent_id else None,
        "org_type": org.org_type,
        "status": org.status,
        "description": org.description,
        "created_at": iso(org.created_at),
        "updated_at": iso(org.updated_at),
    }


def _region_payload(region: OrgRegion, organization_name: str | None = None) -> dict[str, Any]:
    return {
        "id": str(region.id),
        "code": region.code,
        "name": region.name,
        "parent_id": str(region.parent_id) if region.parent_id else None,
        "level": region.level,
        "organization_id": str(region.organization_id) if region.organization_id else None,
        "organization_name": organization_name,
        "status": region.status,
        "description": region.description,
        "created_at": iso(region.created_at),
        "updated_at": iso(region.updated_at),
    }


def list_organizations(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    org_type: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(OrgOrganization.code.ilike(pattern), OrgOrganization.name.ilike(pattern)))
    if status:
        filters.append(OrgOrganization.status == status)
    if org_type:
        filters.append(OrgOrganization.org_type == org_type)

    total = db.scalar(select(func.count(OrgOrganization.id)).where(*filters)) or 0
    rows = db.scalars(
        select(OrgOrganization)
        .where(*filters)
        .order_by(OrgOrganization.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[_organization_payload(org) for org in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def create_organization(
    db: Session, payload: OrgOrganizationCreate, *, operator: str | None = None
) -> dict[str, Any]:
    if db.scalar(select(OrgOrganization.id).where(OrgOrganization.code == payload.code)) is not None:
        raise ConflictError("组织编码已存在", details={"code": payload.code})
    ensure_exists(db, OrgOrganization, payload.parent_id, "上级组织不存在", "parent_id")

    org = OrgOrganization(
        code=payload.code,
        name=payload.name,
        parent_id=payload.parent_id,
        org_type=payload.org_type,
        status=payload.status,
        description=payload.description,
    )
    db.add(org)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="org.organization",
        business_id=str(org.id),
        new_value={"code": org.code, "name": org.name, "org_type": org.org_type},
        reason="新建组织",
    )
    return _organization_payload(org)


def update_organization(
    db: Session,
    organization_id: uuid.UUID,
    payload: OrgOrganizationUpdate,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    org = db.get(OrgOrganization, organization_id)
    if org is None:
        raise NotFoundError("组织不存在", details={"organization_id": str(organization_id)})
    if payload.parent_id is not None:
        if payload.parent_id == organization_id:
            raise ValidationAppError("组织不能将自身设为上级")
        ensure_exists(db, OrgOrganization, payload.parent_id, "上级组织不存在", "parent_id")

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(
        org, payload, required={"name", "org_type", "status"}, old_value=old_value, new_value=new_value
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="org.organization",
        business_id=str(org.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新组织",
    )
    return _organization_payload(org)


def list_regions(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    organization_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(or_(OrgRegion.code.ilike(pattern), OrgRegion.name.ilike(pattern)))
    if organization_id is not None:
        filters.append(OrgRegion.organization_id == organization_id)
    if status:
        filters.append(OrgRegion.status == status)

    total = db.scalar(select(func.count(OrgRegion.id)).where(*filters)) or 0
    rows = db.execute(
        select(OrgRegion, OrgOrganization.name)
        .outerjoin(OrgOrganization, OrgRegion.organization_id == OrgOrganization.id)
        .where(*filters)
        .order_by(OrgRegion.code)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[_region_payload(region, org_name) for region, org_name in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def create_region(db: Session, payload: OrgRegionCreate, *, operator: str | None = None) -> dict[str, Any]:
    if db.scalar(select(OrgRegion.id).where(OrgRegion.code == payload.code)) is not None:
        raise ConflictError("区域编码已存在", details={"code": payload.code})
    ensure_exists(db, OrgRegion, payload.parent_id, "上级区域不存在", "parent_id")
    ensure_exists(db, OrgOrganization, payload.organization_id, "所属组织不存在", "organization_id")

    region = OrgRegion(
        code=payload.code,
        name=payload.name,
        parent_id=payload.parent_id,
        level=payload.level,
        organization_id=payload.organization_id,
        status=payload.status,
        description=payload.description,
    )
    db.add(region)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="org.region",
        business_id=str(region.id),
        new_value={"code": region.code, "name": region.name, "level": region.level},
        reason="新建区域",
    )
    org_name = None
    if region.organization_id:
        org = db.get(OrgOrganization, region.organization_id)
        org_name = org.name if org else None
    return _region_payload(region, org_name)


def update_region(
    db: Session, region_id: uuid.UUID, payload: OrgRegionUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    region = db.get(OrgRegion, region_id)
    if region is None:
        raise NotFoundError("区域不存在", details={"region_id": str(region_id)})
    if payload.parent_id is not None:
        if payload.parent_id == region_id:
            raise ValidationAppError("区域不能将自身设为上级")
        ensure_exists(db, OrgRegion, payload.parent_id, "上级区域不存在", "parent_id")
    ensure_exists(db, OrgOrganization, payload.organization_id, "所属组织不存在", "organization_id")

    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(
        region, payload, required={"name", "level", "status"}, old_value=old_value, new_value=new_value
    )
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="org.region",
        business_id=str(region.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新区域",
    )
    org_name = None
    if region.organization_id:
        org = db.get(OrgOrganization, region.organization_id)
        org_name = org.name if org else None
    return _region_payload(region, org_name)


def organization_options(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(
        select(OrgOrganization.id, OrgOrganization.code, OrgOrganization.name)
        .where(OrgOrganization.status == "ACTIVE")
        .order_by(OrgOrganization.code)
    ).all()
    return [{"id": str(row.id), "code": row.code, "name": row.name} for row in rows]


def region_options(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(
        select(OrgRegion.id, OrgRegion.code, OrgRegion.name, OrgRegion.level)
        .where(OrgRegion.status == "ACTIVE")
        .order_by(OrgRegion.code)
    ).all()
    return [{"id": str(row.id), "code": row.code, "name": row.name, "level": row.level} for row in rows]


def region_summary(db: Session) -> dict[str, Any]:
    """区域与组织数量统计，供资产总览使用。"""
    org_total = db.scalar(select(func.count(OrgOrganization.id))) or 0
    region_total = db.scalar(select(func.count(OrgRegion.id))) or 0
    return {
        "organizations": int(org_total),
        "regions": int(region_total),
        "organization_types": {
            row[0]: int(row[1])
            for row in db.execute(
                select(OrgOrganization.org_type, func.count(OrgOrganization.id)).group_by(
                    OrgOrganization.org_type
                )
            ).all()
        },
        "region_levels": {
            str(row[0]): int(row[1])
            for row in db.execute(
                select(OrgRegion.level, func.count(OrgRegion.id)).group_by(OrgRegion.level)
            ).all()
        },
    }
