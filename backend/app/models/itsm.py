"""运维工单（itsm schema）：工单与事件记录。

工单状态机（设计文档 §5.7）：
OPEN → ASSIGNED → IN_PROGRESS → PENDING_VERIFY → CLOSED
仅 OPEN / ASSIGNED 允许直接取消；关闭必须填写处理结果（resolution）。
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

WORK_ORDER_TYPES = ("FAULT", "MAINTENANCE", "SERVICE_REQUEST", "INSPECTION")
WORK_ORDER_PRIORITIES = ("LOW", "MEDIUM", "HIGH", "URGENT")
WORK_ORDER_STATUSES = (
    "OPEN",
    "ASSIGNED",
    "IN_PROGRESS",
    "PENDING_VERIFY",
    "CLOSED",
    "CANCELLED",
)

WORK_ORDER_TRANSITIONS: dict[str, frozenset[str]] = {
    "OPEN": frozenset({"ASSIGNED", "CANCELLED"}),
    "ASSIGNED": frozenset({"IN_PROGRESS", "CANCELLED"}),
    "IN_PROGRESS": frozenset({"PENDING_VERIFY"}),
    "PENDING_VERIFY": frozenset({"CLOSED"}),
    "CLOSED": frozenset(),
    "CANCELLED": frozenset(),
}

INCIDENT_STATUSES = ("OPEN", "INVESTIGATING", "RESOLVED", "CLOSED")


class WorkOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """工单：故障、维护、服务请求与巡检统一入口。"""

    __tablename__ = "work_orders"
    __table_args__ = (
        UniqueConstraint("alert_id", name="uq_itsm_work_orders_alert_id"),
        CheckConstraint(
            "work_order_type IN ('FAULT','MAINTENANCE','SERVICE_REQUEST','INSPECTION')",
            name="work_order_type",
        ),
        CheckConstraint("priority IN ('LOW','MEDIUM','HIGH','URGENT')", name="priority"),
        CheckConstraint(
            "status IN ('OPEN','ASSIGNED','IN_PROGRESS','PENDING_VERIFY','CLOSED','CANCELLED')",
            name="status",
        ),
        {"schema": "itsm"},
    )

    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # 一个告警只允许转一次工单，重复转单由唯一约束兜底
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("monitoring.alerts.id", ondelete="SET NULL"),
        nullable=True,
    )
    work_order_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="FAULT", server_default="FAULT"
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(
        String(10), nullable=False, default="MEDIUM", server_default="MEDIUM"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="OPEN", server_default="OPEN", index=True
    )
    assignee: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reporter: Mapped[str | None] = mapped_column(String(100), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)


class Incident(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """事件记录：承接告警根因与影响范围，一个告警最多一条。"""

    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("alert_id", name="uq_itsm_incidents_alert_id"),
        CheckConstraint(
            "status IN ('OPEN','INVESTIGATING','RESOLVED','CLOSED')", name="status"
        ),
        {"schema": "itsm"},
    )

    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("monitoring.alerts.id", ondelete="SET NULL"),
        nullable=True,
    )
    work_order_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("itsm.work_orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    impact: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="OPEN", server_default="OPEN"
    )
