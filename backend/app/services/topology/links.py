"""链路维护与拓扑图数据。"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import Asset, TopologyInterface, TopologyLink
from app.schemas.pagination import Page, PageParams
from app.schemas.topology import LinkCreate, LinkUpdate
from app.services.asset_master.common import apply_patch
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit


def _normalize(a_id: uuid.UUID, b_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    return (a_id, b_id) if str(a_id) <= str(b_id) else (b_id, a_id)


def _payload(
    link: TopologyLink,
    *,
    a_name: str | None = None,
    b_name: str | None = None,
    a_asset: str | None = None,
    b_asset: str | None = None,
) -> dict[str, Any]:
    return {
        "id": str(link.id),
        "a_interface_id": str(link.a_interface_id),
        "a_interface_name": a_name,
        "a_asset_name": a_asset,
        "b_interface_id": str(link.b_interface_id),
        "b_interface_name": b_name,
        "b_asset_name": b_asset,
        "status": link.status,
        "description": link.description,
        "created_at": iso(link.created_at),
        "updated_at": iso(link.updated_at),
    }


def list_links(
    db: Session,
    *,
    params: PageParams,
    status: str | None = None,
    keyword: str | None = None,
) -> Page:
    a_interface = TopologyInterface.__table__.alias("a_interface")
    b_interface = TopologyInterface.__table__.alias("b_interface")
    a_asset = Asset.__table__.alias("a_asset")
    b_asset = Asset.__table__.alias("b_asset")

    filters = []
    if status:
        filters.append(TopologyLink.status == status)
    if keyword:
        pattern = like(keyword)
        filters.append(or_(a_interface.c.name.ilike(pattern), b_interface.c.name.ilike(pattern)))

    total = db.scalar(select(func.count(TopologyLink.id)).where(*filters)) or 0
    rows = db.execute(
        select(
            TopologyLink,
            a_interface.c.name,
            b_interface.c.name,
            a_asset.c.name,
            b_asset.c.name,
        )
        .outerjoin(a_interface, TopologyLink.a_interface_id == a_interface.c.id)
        .outerjoin(b_interface, TopologyLink.b_interface_id == b_interface.c.id)
        .outerjoin(a_asset, a_interface.c.asset_id == a_asset.c.id)
        .outerjoin(b_asset, b_interface.c.asset_id == b_asset.c.id)
        .where(*filters)
        .order_by(TopologyLink.created_at)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        _payload(
            link,
            a_name=a_name,
            b_name=b_name,
            a_asset=a_asset_name,
            b_asset=b_asset_name,
        )
        for link, a_name, b_name, a_asset_name, b_asset_name in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def create_link(db: Session, payload: LinkCreate, *, operator: str | None = None) -> dict[str, Any]:
    if payload.a_interface_id == payload.b_interface_id:
        raise ValidationAppError("链路两端不能是同一接口")
    a_interface = db.get(TopologyInterface, payload.a_interface_id)
    if a_interface is None:
        raise NotFoundError("A 端接口不存在", details={"interface_id": str(payload.a_interface_id)})
    b_interface = db.get(TopologyInterface, payload.b_interface_id)
    if b_interface is None:
        raise NotFoundError("B 端接口不存在", details={"interface_id": str(payload.b_interface_id)})

    a_id, b_id = _normalize(payload.a_interface_id, payload.b_interface_id)
    exists = db.scalar(
        select(TopologyLink.id).where(
            TopologyLink.a_interface_id == a_id, TopologyLink.b_interface_id == b_id
        )
    )
    if exists is not None:
        raise ConflictError(
            "该接口对之间已存在链路", details={"a_interface_id": str(a_id), "b_interface_id": str(b_id)}
        )
    used = db.scalar(
        select(TopologyLink.id).where(
            or_(
                TopologyLink.a_interface_id.in_([a_id, b_id]),
                TopologyLink.b_interface_id.in_([a_id, b_id]),
            )
        )
    )
    if used is not None:
        raise ConflictError("接口已存在链路，请先删除原链路", details={"link_id": str(used)})

    link = TopologyLink(
        a_interface_id=a_id,
        b_interface_id=b_id,
        status=payload.status,
        description=payload.description,
    )
    db.add(link)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="topology.link",
        business_id=str(link.id),
        new_value={
            "a_interface_id": str(a_id),
            "b_interface_id": str(b_id),
            "status": link.status,
        },
        reason="新建链路",
    )
    return _payload(link, a_name=a_interface.name, b_name=b_interface.name)


def update_link(
    db: Session, link_id: uuid.UUID, payload: LinkUpdate, *, operator: str | None = None
) -> dict[str, Any]:
    link = db.get(TopologyLink, link_id)
    if link is None:
        raise NotFoundError("链路不存在", details={"link_id": str(link_id)})
    old_value: dict[str, Any] = {}
    new_value: dict[str, Any] = {}
    apply_patch(link, payload, required={"status"}, old_value=old_value, new_value=new_value)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="topology.link",
        business_id=str(link.id),
        old_value=old_value,
        new_value=new_value,
        reason="更新链路",
    )
    return _payload(link)


def topology_graph(db: Session, *, site_id: uuid.UUID | None = None) -> dict[str, Any]:
    """返回资产节点与链路边，供前端绘制基础拓扑图。"""
    interface_filters = []
    if site_id is not None:
        interface_filters.append(Asset.site_id == site_id)

    rows = db.execute(
        select(TopologyInterface, Asset)
        .join(Asset, TopologyInterface.asset_id == Asset.id)
        .where(*interface_filters)
        .order_by(Asset.name, TopologyInterface.name)
    ).all()

    nodes: dict[str, dict[str, Any]] = {}
    interface_map: dict[str, TopologyInterface] = {}
    for interface, asset in rows:
        interface_map[str(interface.id)] = interface
        node = nodes.setdefault(
            str(asset.id),
            {
                "id": str(asset.id),
                "label": asset.name,
                "status": asset.status,
                "site_id": str(asset.site_id) if asset.site_id else None,
                "interfaces": [],
            },
        )
        node["interfaces"].append(
            {"id": str(interface.id), "name": interface.name, "status": interface.status}
        )

    links = db.scalars(select(TopologyLink).order_by(TopologyLink.created_at)).all()
    edges = []
    for link in links:
        if str(link.a_interface_id) not in interface_map or str(link.b_interface_id) not in interface_map:
            continue
        a_interface = interface_map[str(link.a_interface_id)]
        b_interface = interface_map[str(link.b_interface_id)]
        edges.append(
            {
                "id": str(link.id),
                "source": str(a_interface.asset_id),
                "target": str(b_interface.asset_id),
                "source_interface": a_interface.name,
                "target_interface": b_interface.name,
                "status": link.status,
            }
        )
    return {"nodes": list(nodes.values()), "edges": edges}
