"""规则引擎建议：离线设备、未处理告警、低库存与逾期工单。

只做只读分析，不提供任何设备控制或自动执行入口。
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import (
    RECOMMENDATION_TRANSITIONS,
    Asset,
    InsightRecommendation,
    MonitorAlert,
    MonitorStatusSnapshot,
    SparePart,
    StockItem,
    WorkOrder,
)
from app.schemas.pagination import Page, PageParams
from app.services.catalog.common import iso, like
from app.services.ipam.audit import record as record_audit

RULE_CODES = (
    "OFFLINE_ASSET",
    "UNRESOLVED_ALERT",
    "LOW_STOCK_PART",
    "OVERDUE_WORK_ORDER",
)
_MAX_HITS_PER_RULE = 100


def _payload(rec: InsightRecommendation) -> dict[str, Any]:
    return {
        "id": str(rec.id),
        "rule_code": rec.rule_code,
        "dedup_key": rec.dedup_key,
        "category": rec.category,
        "severity": rec.severity,
        "title": rec.title,
        "summary": rec.summary,
        "evidence": rec.evidence,
        "asset_id": str(rec.asset_id) if rec.asset_id else None,
        "status": rec.status,
        "handled_by": rec.handled_by,
        "handled_at": iso(rec.handled_at),
        "generated_at": iso(rec.generated_at),
        "created_at": iso(rec.created_at),
    }


def get_recommendation_or_404(db: Session, rec_id: uuid.UUID) -> InsightRecommendation:
    rec = db.get(InsightRecommendation, rec_id)
    if rec is None:
        raise NotFoundError("建议不存在", details={"recommendation_id": str(rec_id)})
    return rec


def list_recommendations(
    db: Session,
    *,
    params: PageParams,
    keyword: str | None = None,
    status: str | None = None,
    category: str | None = None,
    severity: str | None = None,
    asset_id: uuid.UUID | None = None,
) -> Page:
    filters = []
    if keyword:
        pattern = like(keyword)
        filters.append(
            or_(
                InsightRecommendation.title.ilike(pattern),
                InsightRecommendation.summary.ilike(pattern),
                InsightRecommendation.rule_code.ilike(pattern),
            )
        )
    if status:
        filters.append(InsightRecommendation.status == status)
    if category:
        filters.append(InsightRecommendation.category == category)
    if severity:
        filters.append(InsightRecommendation.severity == severity)
    if asset_id is not None:
        filters.append(InsightRecommendation.asset_id == asset_id)

    total = db.scalar(select(func.count(InsightRecommendation.id)).where(*filters)) or 0
    rows = db.scalars(
        select(InsightRecommendation)
        .where(*filters)
        .order_by(InsightRecommendation.generated_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[_payload(rec) for rec in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def recommendation_summary(db: Session) -> dict[str, Any]:
    by_status = {
        status: count
        for status, count in db.execute(
            select(InsightRecommendation.status, func.count(InsightRecommendation.id)).group_by(
                InsightRecommendation.status
            )
        ).all()
    }
    by_category = {
        category: count
        for category, count in db.execute(
            select(InsightRecommendation.category, func.count(InsightRecommendation.id)).group_by(
                InsightRecommendation.category
            )
        ).all()
    }
    by_severity = {
        severity: count
        for severity, count in db.execute(
            select(InsightRecommendation.severity, func.count(InsightRecommendation.id)).group_by(
                InsightRecommendation.severity
            )
        ).all()
    }
    return {
        "total": db.scalar(select(func.count(InsightRecommendation.id))) or 0,
        "new": by_status.get("NEW", 0),
        "by_status": by_status,
        "by_category": by_category,
        "by_severity": by_severity,
    }


def _offline_assets(db: Session) -> list[dict[str, Any]]:
    """每个资产只取最近一次快照，离线即生成建议。"""
    ranked = (
        select(
            MonitorStatusSnapshot.asset_id,
            MonitorStatusSnapshot.state,
            MonitorStatusSnapshot.checked_at,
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
        select(Asset, ranked.c.checked_at)
        .join(ranked, ranked.c.asset_id == Asset.id)
        .where(ranked.c.rank_no == 1, ranked.c.state == "OFFLINE")
        .limit(_MAX_HITS_PER_RULE)
    ).all()
    return [
        {
            "rule_code": "OFFLINE_ASSET",
            "dedup_key": str(asset.id),
            "category": "DEVICE",
            "severity": "HIGH",
            "title": f"设备离线：{asset.name}",
            "summary": "最近一次状态采集为离线，建议检查供电、链路与端口状态。",
            "evidence": {
                "asset_id": str(asset.id),
                "asset_no": asset.asset_no,
                "state": "OFFLINE",
                "checked_at": iso(checked_at),
            },
            "asset_id": asset.id,
        }
        for asset, checked_at in rows
    ]


def _unresolved_alerts(db: Session) -> list[dict[str, Any]]:
    alerts = db.scalars(
        select(MonitorAlert)
        .where(
            MonitorAlert.status.in_(("OPEN", "ACKNOWLEDGED")),
            MonitorAlert.severity.in_(("CRITICAL", "HIGH")),
        )
        .order_by(MonitorAlert.occurred_at.desc())
        .limit(_MAX_HITS_PER_RULE)
    ).all()
    return [
        {
            "rule_code": "UNRESOLVED_ALERT",
            "dedup_key": str(alert.id),
            "category": "ALERT",
            "severity": alert.severity,
            "title": f"未处理告警：{alert.title}",
            "summary": (
                f"告警级别 {alert.severity}，自 {iso(alert.occurred_at)} 起未处理，"
                "建议确认影响范围并按需转工单。"
            ),
            "evidence": {
                "alert_id": str(alert.id),
                "status": alert.status,
                "severity": alert.severity,
                "occurred_at": iso(alert.occurred_at),
            },
            "asset_id": alert.asset_id,
        }
        for alert in alerts
    ]


def _low_stock_parts(db: Session) -> list[dict[str, Any]]:
    stock_sum = (
        select(
            StockItem.part_id.label("part_id"),
            func.coalesce(func.sum(StockItem.quantity), 0).label("total"),
        )
        .group_by(StockItem.part_id)
        .subquery()
    )
    rows = db.execute(
        select(SparePart, func.coalesce(stock_sum.c.total, 0))
        .outerjoin(stock_sum, SparePart.id == stock_sum.c.part_id)
        .where(
            SparePart.status == "ACTIVE",
            func.coalesce(stock_sum.c.total, 0) < SparePart.min_stock,
        )
        .order_by(SparePart.code)
        .limit(_MAX_HITS_PER_RULE)
    ).all()
    return [
        {
            "rule_code": "LOW_STOCK_PART",
            "dedup_key": str(part.id),
            "category": "INVENTORY",
            "severity": "MEDIUM",
            "title": f"备件低于安全库存：{part.name}",
            "summary": (
                f"当前库存 {total_quantity}{part.unit}，安全库存 {part.min_stock}{part.unit}，"
                "建议安排补货。"
            ),
            "evidence": {
                "part_id": str(part.id),
                "code": part.code,
                "total_quantity": int(total_quantity),
                "min_stock": part.min_stock,
            },
            "asset_id": None,
        }
        for part, total_quantity in rows
    ]


def _overdue_work_orders(db: Session) -> list[dict[str, Any]]:
    now = datetime.now(UTC)
    orders = db.scalars(
        select(WorkOrder)
        .where(
            WorkOrder.due_at.is_not(None),
            WorkOrder.due_at < now,
            WorkOrder.status.not_in(("CLOSED", "CANCELLED")),
        )
        .order_by(WorkOrder.due_at)
        .limit(_MAX_HITS_PER_RULE)
    ).all()
    return [
        {
            "rule_code": "OVERDUE_WORK_ORDER",
            "dedup_key": str(order.id),
            "category": "WORK_ORDER",
            "severity": "HIGH" if order.priority == "URGENT" else "MEDIUM",
            "title": f"工单逾期：{order.code}",
            "summary": (
                f"工单「{order.title}」已超过截止时间 {iso(order.due_at)}，"
                f"当前状态 {order.status}，建议跟进处理进度。"
            ),
            "evidence": {
                "work_order_id": str(order.id),
                "code": order.code,
                "status": order.status,
                "priority": order.priority,
                "due_at": iso(order.due_at),
            },
            "asset_id": order.asset_id,
        }
        for order in orders
    ]


def generate_recommendations(db: Session, *, operator: str | None = None) -> dict[str, Any]:
    """运行全部规则：新增/更新建议，并把已消失的问题自动置为已解决。"""
    hits: list[dict[str, Any]] = []
    hits.extend(_offline_assets(db))
    hits.extend(_unresolved_alerts(db))
    hits.extend(_low_stock_parts(db))
    hits.extend(_overdue_work_orders(db))

    now = datetime.now(UTC)
    created = 0
    updated = 0
    hit_keys = {(hit["rule_code"], hit["dedup_key"]) for hit in hits}

    for hit in hits:
        existing = db.scalar(
            select(InsightRecommendation).where(
                InsightRecommendation.rule_code == hit["rule_code"],
                InsightRecommendation.dedup_key == hit["dedup_key"],
            )
        )
        if existing is None:
            record = InsightRecommendation(
                rule_code=hit["rule_code"],
                dedup_key=hit["dedup_key"],
                category=hit["category"],
                severity=hit["severity"],
                title=hit["title"],
                summary=hit["summary"],
                evidence=hit["evidence"],
                asset_id=hit["asset_id"],
                status="NEW",
                generated_at=now,
            )
            db.add(record)
            created += 1
            continue

        existing.title = hit["title"]
        existing.summary = hit["summary"]
        existing.severity = hit["severity"]
        existing.category = hit["category"]
        existing.evidence = hit["evidence"]
        existing.asset_id = hit["asset_id"] or existing.asset_id
        existing.generated_at = now
        # 已忽略的建议不重复打扰；已解决的问题再次出现时重新打开
        if existing.status == "RESOLVED":
            existing.status = "NEW"
            existing.handled_by = None
            existing.handled_at = None
        if existing.status != "DISMISSED":
            updated += 1

    stale = db.scalars(
        select(InsightRecommendation).where(
            InsightRecommendation.rule_code.in_(RULE_CODES),
            InsightRecommendation.status.in_(("NEW", "ACKNOWLEDGED")),
        )
    ).all()
    resolved = 0
    for record in stale:
        if (record.rule_code, record.dedup_key) in hit_keys:
            continue
        record.status = "RESOLVED"
        record.handled_by = "rule-engine"
        record.handled_at = now
        resolved += 1

    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="ai.recommendation",
        business_id="generate",
        new_value={"created": created, "updated": updated, "resolved": resolved},
        reason="运行规则引擎生成辅助建议",
    )
    return {
        "active": len(hits),
        "created": created,
        "updated": updated,
        "resolved": resolved,
        "generated_at": iso(now),
    }


def update_recommendation_status(
    db: Session,
    rec_id: uuid.UUID,
    target: str,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    record = get_recommendation_or_404(db, rec_id)
    if target not in RECOMMENDATION_TRANSITIONS.get(record.status, frozenset()):
        raise ConflictError(
            "当前状态不允许该处置", details={"from": record.status, "to": target}
        )
    previous = record.status
    record.status = target
    record.handled_by = operator
    record.handled_at = datetime.now(UTC)
    db.flush()
    record_audit(
        db,
        operator=operator,
        operation_type="TRANSITION",
        business_type="ai.recommendation",
        business_id=str(record.id),
        old_value={"status": previous},
        new_value={"status": target},
        reason="处置辅助建议",
    )
    return _payload(record)
