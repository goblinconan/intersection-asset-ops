"""资产主数据（asset schema）：分类、型号、资产主表、生命周期与归属。

资产状态机（设计文档 §5.5）：
DRAFT → REGISTERED → IN_STOCK → ASSIGNED → INSTALLING → ACTIVE → MAINTENANCE → RETIRED → DISPOSED
允许的分支见 ASSET_TRANSITIONS；每次状态变化都写入 asset.asset_lifecycle_events。
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

ASSET_STATUSES = (
    "DRAFT",
    "REGISTERED",
    "IN_STOCK",
    "ASSIGNED",
    "INSTALLING",
    "ACTIVE",
    "MAINTENANCE",
    "RETIRED",
    "DISPOSED",
)

# 允许的状态迁移；未列出的组合一律拒绝
ASSET_TRANSITIONS: dict[str, frozenset[str]] = {
    "DRAFT": frozenset({"REGISTERED"}),
    "REGISTERED": frozenset({"IN_STOCK", "DISPOSED"}),
    "IN_STOCK": frozenset({"ASSIGNED", "INSTALLING", "RETIRED"}),
    "ASSIGNED": frozenset({"INSTALLING", "IN_STOCK", "RETIRED"}),
    "INSTALLING": frozenset({"ACTIVE", "RETIRED"}),
    "ACTIVE": frozenset({"MAINTENANCE", "RETIRED"}),
    "MAINTENANCE": frozenset({"ACTIVE", "RETIRED"}),
    "RETIRED": frozenset({"DISPOSED"}),
    "DISPOSED": frozenset(),
}


class AssetCategory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """设备分类：支持树形子类。"""

    __tablename__ = "asset_categories"
    __table_args__ = ({"schema": "asset"},)

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.asset_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class DeviceModel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """设备型号：厂商 + 型号唯一，归属一个分类。"""

    __tablename__ = "device_models"
    __table_args__ = (
        UniqueConstraint("vendor", "model", name="uq_asset_device_models_vendor_model"),
        {"schema": "asset"},
    )

    vendor: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.asset_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Asset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """资产主表：设备台账的唯一主数据来源。"""

    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT','REGISTERED','IN_STOCK','ASSIGNED','INSTALLING',"
            "'ACTIVE','MAINTENANCE','RETIRED','DISPOSED')",
            name="status",
        ),
        {"schema": "asset"},
    )

    asset_no: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    serial_no: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.asset_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    model_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.device_models.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("site.sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    room_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("site.rooms.id", ondelete="SET NULL"), nullable=True
    )
    rack_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("site.racks.id", ondelete="SET NULL"), nullable=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("org.organizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="DRAFT", server_default="DRAFT", index=True
    )
    purchased_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    installed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class AssetLifecycleEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """资产生命周期事件：创建、更新、状态迁移、领用与归还。"""

    __tablename__ = "asset_lifecycle_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('CREATE','UPDATE','TRANSITION','ASSIGN','RETURN')",
            name="event_type",
        ),
        {"schema": "asset"},
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    operator: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AssetAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """资产归属与责任人：同一资产同一时间只允许一条 ACTIVE 记录。"""

    __tablename__ = "asset_assignments"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE','RETURNED')", name="status"),
        {"schema": "asset"},
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    org_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("org.organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    custodian: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
