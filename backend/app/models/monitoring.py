"""监控（monitoring schema）：监控源、资产映射、状态快照与告警。

与设计文档 §5.6 对应：
- 监控源统一描述 Zabbix/LibreNMS/SNMP/人工上报四类接入；
- 资产映射把外部监控对象绑定到资产台账，同一资产在同一监控源下唯一；
- 状态快照只追加，用于设备在线率与最近状态查询；
- 告警以（监控源, 外部告警号）唯一，重复上报幂等更新。
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

MONITOR_SOURCE_TYPES = ("ZABBIX", "LIBRENMS", "SNMP", "MANUAL")
MONITOR_SOURCE_STATUSES = ("ACTIVE", "DISABLED")
SNAPSHOT_STATES = ("ONLINE", "OFFLINE", "UNKNOWN")
ALERT_SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")
ALERT_STATUSES = ("OPEN", "ACKNOWLEDGED", "RESOLVED", "CLOSED")

# 告警允许的处理迁移；转工单时由 OPEN 进入 ACKNOWLEDGED
ALERT_TRANSITIONS: dict[str, frozenset[str]] = {
    "OPEN": frozenset({"ACKNOWLEDGED", "RESOLVED"}),
    "ACKNOWLEDGED": frozenset({"RESOLVED"}),
    "RESOLVED": frozenset({"CLOSED"}),
    "CLOSED": frozenset(),
}


class MonitorSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """监控源：一个外部监控系统或一路人工上报通道。"""

    __tablename__ = "monitor_sources"
    __table_args__ = (
        CheckConstraint("source_type IN ('ZABBIX','LIBRENMS','SNMP','MANUAL')", name="source_type"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "monitoring"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    endpoint: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class MonitorAssetMapping(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """资产映射：监控源中的外部对象与资产台账一一对应。"""

    __tablename__ = "asset_mappings"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_monitoring_asset_mappings_source_external"),
        UniqueConstraint("asset_id", "source_id", name="uq_monitoring_asset_mappings_asset_source"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "monitoring"},
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("monitoring.monitor_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class MonitorStatusSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """状态快照：一次采集结果，只追加不改写。"""

    __tablename__ = "status_snapshots"
    __table_args__ = (
        Index("ix_status_snapshots_asset_checked", "asset_id", "checked_at"),
        CheckConstraint("state IN ('ONLINE','OFFLINE','UNKNOWN')", name="state"),
        CheckConstraint("latency_ms IS NULL OR latency_ms >= 0", name="latency_ms"),
        {"schema": "monitoring"},
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("monitoring.monitor_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str | None] = mapped_column(String(500), nullable=True)


class MonitorAlert(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """告警：外部告警号在监控源内唯一，处理动作留痕。"""

    __tablename__ = "alerts"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_monitoring_alerts_source_external"),
        CheckConstraint("severity IN ('CRITICAL','HIGH','MEDIUM','LOW','INFO')", name="severity"),
        CheckConstraint("status IN ('OPEN','ACKNOWLEDGED','RESOLVED','CLOSED')", name="status"),
        {"schema": "monitoring"},
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("monitoring.monitor_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False, default="MEDIUM", server_default="MEDIUM"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="OPEN", server_default="OPEN", index=True
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
