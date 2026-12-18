"""设备状态快照：采集上报、查询与总体在线情况统计。"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Asset, MonitorAlert, MonitorAssetMapping, MonitorSource, MonitorStatusSnapshot
from app.schemas.monitoring import SnapshotCreate
from app.schemas.pagination import Page, PageParams
from app.services.asset_master.common import ensure_exists
from app.services.catalog.common import iso
from app.services.ipam.audit import record as record_audit


def _payload(
    snapshot: MonitorStatusSnapshot,
    *,
    asset: Asset | None = None,
    source: MonitorSource | None = None,
) -> dict[str, Any]:
    return {
        "id": str(snapshot.id),
        "asset_id": str(snapshot.asset_id),
        "asset_no": asset.asset_no if asset else None,
        "asset_name": asset.name if asset else None,
        "source_id": str(snapshot.source_id),
        "source_name": source.name if source else None,
        "state": snapshot.state,
        "checked_at": iso(snapshot.checked_at),
        "latency_ms": snapshot.latency_ms,
        "message": snapshot.message,
        "created_at": iso(snapshot.created_at),
    }


def report_snapshot(
    db: Session, payload: SnapshotCreate, *, operator: str | None = None
) -> dict[str, Any]:
    ensure_exists(db, Asset, payload.asset_id, "资产不存在", "asset_id")
    ensure_exists(db, MonitorSource, payload.source_id, "监控源不存在", "source_id")

    snapshot = MonitorStatusSnapshot(
        asset_id=payload.asset_id,
        source_id=payload.source_id,
        state=payload.state,
        checked_at=payload.checked_at or datetime.now(UTC),
        latency_ms=payload.latency_ms,
        message=payload.message,
    )
    db.add(snapshot)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="monitoring.status_snapshot",
        business_id=str(snapshot.id),
        new_value={
            "asset_id": str(snapshot.asset_id),
            "state": snapshot.state,
            "checked_at": iso(snapshot.checked_at),
        },
        reason="上报设备状态快照",
    )
    return _payload(
        snapshot,
        asset=db.get(Asset, snapshot.asset_id),
        source=db.get(MonitorSource, snapshot.source_id),
    )


def list_snapshots(
    db: Session,
    *,
    params: PageParams,
    asset_id: uuid.UUID | None = None,
    source_id: uuid.UUID | None = None,
    state: str | None = None,
) -> Page:
    filters = []
    if asset_id is not None:
        filters.append(MonitorStatusSnapshot.asset_id == asset_id)
    if source_id is not None:
        filters.append(MonitorStatusSnapshot.source_id == source_id)
    if state:
        filters.append(MonitorStatusSnapshot.state == state)

    base = (
        select(MonitorStatusSnapshot, Asset, MonitorSource)
        .outerjoin(Asset, MonitorStatusSnapshot.asset_id == Asset.id)
        .outerjoin(MonitorSource, MonitorStatusSnapshot.source_id == MonitorSource.id)
        .where(*filters)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(MonitorStatusSnapshot.checked_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [_payload(snapshot, asset=asset, source=source) for snapshot, asset, source in rows]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def monitoring_summary(db: Session) -> dict[str, Any]:
    """设备状态总览：每个资产只取最近一次快照计入在线/离线/未知。"""
    ranked = (
        select(
            MonitorStatusSnapshot.asset_id,
            MonitorStatusSnapshot.state,
            func.row_number()
            .over(
                partition_by=MonitorStatusSnapshot.asset_id,
                order_by=(
                    MonitorStatusSnapshot.checked_at.desc(),
                    MonitorStatusSnapshot.created_at.desc(),
                ),
            )
            .label("rank_no"),
        )
        .subquery()
    )
    rows = db.execute(select(ranked.c.state).where(ranked.c.rank_no == 1)).all()
    states = {"ONLINE": 0, "OFFLINE": 0, "UNKNOWN": 0}
    for (state,) in rows:
        states[state] = states.get(state, 0) + 1

    total_assets = db.scalar(select(func.count(Asset.id))) or 0
    latest_count = len(rows)
    return {
        "sources": db.scalar(select(func.count(MonitorSource.id))) or 0,
        "active_sources": db.scalar(
            select(func.count(MonitorSource.id)).where(MonitorSource.status == "ACTIVE")
        )
        or 0,
        "mappings": db.scalar(select(func.count(MonitorAssetMapping.id))) or 0,
        "snapshots": db.scalar(select(func.count(MonitorStatusSnapshot.id))) or 0,
        "open_alerts": db.scalar(
            select(func.count(MonitorAlert.id)).where(
                MonitorAlert.status.in_(("OPEN", "ACKNOWLEDGED"))
            )
        )
        or 0,
        "devices": {
            **states,
            "NO_DATA": max(total_assets - latest_count, 0),
            "total": total_assets,
        },
    }
