"""路口基础信息。"""

import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Intersection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """路口：IP 规划与设备的归属主体。"""

    __tablename__ = "intersections"
    __table_args__ = (
        CheckConstraint("status IN ('PLANNING','ACTIVE','SUSPENDED','DISABLED')", name="status"),
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("regions.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PLANNING", server_default="PLANNING"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
