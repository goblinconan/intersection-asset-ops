"""拓扑（topology schema）：设备接口与链路关系。"""

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

INTERFACE_STATUSES = ("UP", "DOWN", "DISABLED")
LINK_STATUSES = ("PLANNED", "UP", "DOWN", "DISABLED")


class TopologyInterface(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """设备接口：一台资产下的端口，名称在资产内唯一。"""

    __tablename__ = "interfaces"
    __table_args__ = (
        UniqueConstraint("asset_id", "name", name="uq_topology_interfaces_asset_name"),
        CheckConstraint("status IN ('UP','DOWN','DISABLED')", name="status"),
        {"schema": "topology"},
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    mac: Mapped[str | None] = mapped_column(String(32), nullable=True)
    speed_mbps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="UP", server_default="UP")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class TopologyLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """链路：两条接口之间的连接，禁止自连，同一对接口唯一。"""

    __tablename__ = "links"
    __table_args__ = (
        UniqueConstraint("a_interface_id", "b_interface_id", name="uq_topology_links_pair"),
        CheckConstraint("a_interface_id <> b_interface_id", name="distinct_interfaces"),
        CheckConstraint("status IN ('PLANNED','UP','DOWN','DISABLED')", name="status"),
        {"schema": "topology"},
    )

    a_interface_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("topology.interfaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    b_interface_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("topology.interfaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PLANNED", server_default="PLANNED"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
