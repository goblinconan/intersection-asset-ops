"""GIS 总览：站点坐标、设备在线分布与运维指标聚合。

坐标为数值列，本阶段不引入 PostGIS；前端使用归一化坐标绘制点位示意图。
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Asset,
    InsightRecommendation,
    MonitorAlert,
    MonitorStatusSnapshot,
    Site,
    SparePart,
    StockItem,
    WorkOrder,
)
from app.services.catalog.common import iso


def _latest_states(db: Session) -> dict[Any, dict[str, int]]:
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
    rows = db.execute(
        select(Asset.site_id, ranked.c.state)
        .join(ranked, ranked.c.asset_id == Asset.id)
        .where(ranked.c.rank_no == 1)
    ).all()
    states: dict[Any, dict[str, int]] = {}
    for site_id, state in rows:
        bucket = states.setdefault(site_id, {"ONLINE": 0, "OFFLINE": 0, "UNKNOWN": 0})
        bucket[state] = bucket.get(state, 0) + 1
    return states


def gis_overview(db: Session) -> dict[str, Any]:
    sites = db.scalars(select(Site).order_by(Site.code)).all()
    asset_counts = {
        site_id: count
        for site_id, count in db.execute(
            select(Asset.site_id, func.count(Asset.id))
            .where(Asset.site_id.is_not(None))
            .group_by(Asset.site_id)
        ).all()
    }
    alert_counts = {
        site_id: count
        for site_id, count in db.execute(
            select(Asset.site_id, func.count(MonitorAlert.id))
            .join(MonitorAlert, MonitorAlert.asset_id == Asset.id)
            .where(
                Asset.site_id.is_not(None),
                MonitorAlert.status.in_(("OPEN", "ACKNOWLEDGED")),
            )
            .group_by(Asset.site_id)
        ).all()
    }
    work_order_counts = {
        site_id: count
        for site_id, count in db.execute(
            select(Asset.site_id, func.count(WorkOrder.id))
            .join(WorkOrder, WorkOrder.asset_id == Asset.id)
            .where(
                Asset.site_id.is_not(None),
                WorkOrder.status.not_in(("CLOSED", "CANCELLED")),
            )
            .group_by(Asset.site_id)
        ).all()
    }
    latest = _latest_states(db)

    online = sum(bucket.get("ONLINE", 0) for bucket in latest.values())
    offline = sum(bucket.get("OFFLINE", 0) for bucket in latest.values())
    unknown = sum(bucket.get("UNKNOWN", 0) for bucket in latest.values())
    total_assets = db.scalar(select(func.count(Asset.id))) or 0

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

    site_items = []
    for site in sites:
        bucket = latest.get(site.id, {})
        site_assets = asset_counts.get(site.id, 0)
        site_online = bucket.get("ONLINE", 0)
        site_offline = bucket.get("OFFLINE", 0)
        site_unknown = bucket.get("UNKNOWN", 0)
        site_items.append(
            {
                "id": str(site.id),
                "code": site.code,
                "name": site.name,
                "status": site.status,
                "longitude": float(site.longitude) if site.longitude is not None else None,
                "latitude": float(site.latitude) if site.latitude is not None else None,
                "address": site.address,
                "asset_count": site_assets,
                "online_count": site_online,
                "offline_count": site_offline,
                "unknown_count": site_unknown,
                "no_data_count": max(site_assets - site_online - site_offline - site_unknown, 0),
                "open_alerts": alert_counts.get(site.id, 0),
                "open_work_orders": work_order_counts.get(site.id, 0),
            }
        )

    mapped = sum(1 for site in sites if site.longitude is not None and site.latitude is not None)
    return {
        "summary": {
            "sites": len(sites),
            "mapped_sites": mapped,
            "assets": total_assets,
            "online": online,
            "offline": offline,
            "unknown": unknown,
            "no_data": max(total_assets - online - offline - unknown, 0),
            "open_alerts": db.scalar(
                select(func.count(MonitorAlert.id)).where(
                    MonitorAlert.status.in_(("OPEN", "ACKNOWLEDGED"))
                )
            )
            or 0,
            "open_work_orders": db.scalar(
                select(func.count(WorkOrder.id)).where(
                    WorkOrder.status.not_in(("CLOSED", "CANCELLED"))
                )
            )
            or 0,
            "low_stock_parts": low_stock,
            "new_recommendations": db.scalar(
                select(func.count(InsightRecommendation.id)).where(
                    InsightRecommendation.status == "NEW"
                )
            )
            or 0,
        },
        "sites": site_items,
        "updated_at": iso(datetime.now(UTC)),
    }
