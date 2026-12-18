"""路口与位置（site schema）：路口、机房、机柜。

经纬度以数值列保存，PostGIS 几何列（geom）随 P5 的 GIS 能力一并加入，
届时由经纬度回填并建立 GiST 索引，避免本阶段引入未被使用的空间依赖。
"""

import uuid
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Site(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """路口/场地：资产安装位置的顶层主体。"""

    __tablename__ = "sites"
    __table_args__ = (
        CheckConstraint("status IN ('PLANNING','ACTIVE','SUSPENDED','DISABLED')", name="status"),
        CheckConstraint("longitude IS NULL OR (longitude BETWEEN -180 AND 180)", name="longitude"),
        CheckConstraint("latitude IS NULL OR (latitude BETWEEN -90 AND 90)", name="latitude"),
        {"schema": "site"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("org.regions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("org.organizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PLANNING", server_default="PLANNING"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Room(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """机房：路口下的设备承载空间。"""

    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("site_id", "room_code", name="uq_site_rooms_site_id_room_code"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "site"},
    )

    site_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("site.sites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    floor: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Rack(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """机柜：机房内的安装单元。"""

    __tablename__ = "racks"
    __table_args__ = (
        UniqueConstraint("room_id", "rack_code", name="uq_site_racks_room_id_rack_code"),
        CheckConstraint("u_height BETWEEN 1 AND 60", name="u_height"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "site"},
    )

    room_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("site.rooms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rack_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    u_height: Mapped[int] = mapped_column(nullable=False, default=42, server_default=text("42"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
