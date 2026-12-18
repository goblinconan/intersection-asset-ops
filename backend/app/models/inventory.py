"""备件库存（inventory schema）：仓库、备件、库存与出入库流水。"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

STOCK_MOVEMENT_TYPES = ("INBOUND", "OUTBOUND", "ADJUST")


class Warehouse(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """备件仓库，可挂在路口/机房所在站点下。"""

    __tablename__ = "warehouses"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "inventory"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("site.sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    manager: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="ACTIVE", server_default="ACTIVE"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class SparePart(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """备件目录，最小库存用于缺货提醒。"""

    __tablename__ = "spare_parts"
    __table_args__ = (
        CheckConstraint("min_stock >= 0", name="min_stock"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "inventory"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    specification: Mapped[str | None] = mapped_column(String(200), nullable=True)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="个", server_default="个")
    min_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="ACTIVE", server_default="ACTIVE"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class StockItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """备件在某仓库的当前库存，同一备件同一仓库唯一。"""

    __tablename__ = "stock_items"
    __table_args__ = (
        UniqueConstraint("part_id", "warehouse_id", name="uq_inventory_stock_items_part_warehouse"),
        CheckConstraint("quantity >= 0", name="quantity"),
        {"schema": "inventory"},
    )

    part_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventory.spare_parts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventory.warehouses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    location: Mapped[str | None] = mapped_column(String(100), nullable=True)


class StockMovement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """出入库流水：记录变动前后数量，可关联工单核算消耗。"""

    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("movement_type IN ('INBOUND','OUTBOUND','ADJUST')", name="movement_type"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("before_quantity >= 0", name="before_quantity"),
        CheckConstraint("after_quantity >= 0", name="after_quantity"),
        {"schema": "inventory"},
    )

    part_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventory.spare_parts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventory.warehouses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    before_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    after_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    work_order_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("itsm.work_orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    operator: Mapped[str | None] = mapped_column(String(100), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
