"""设备与设备 IP 绑定。

设备更换 IP 时不删除旧记录，而是结束原绑定的有效期并新建绑定，
因此同一 IP 在同一时间段内只允许存在一条有效绑定（GiST 排他约束）。
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, ExcludeConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class DeviceType(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """设备类型字典：信号机、电子警察、视频监控等。"""

    __tablename__ = "device_types"
    __table_args__ = ()

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="OTHER", server_default="OTHER")
    sort_order: Mapped[int] = mapped_column(nullable=False, default=100, server_default=text("100"))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Device(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """路口设备。设备编号在路口内唯一。"""

    __tablename__ = "devices"
    __table_args__ = (
        UniqueConstraint("intersection_id", "device_code", name="uq_devices_intersection_id_device_code"),
        CheckConstraint(
            "status IN ('PLANNED','ONLINE','OFFLINE','FAULT','RETIRED')", name="status"
        ),
    )

    intersection_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("intersections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    device_type_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("device_types.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    device_code: Mapped[str] = mapped_column(String(100), nullable=False)
    device_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    manufacturer: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    mac_address: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PLANNED", server_default="PLANNED"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class DeviceIp(UUIDPrimaryKeyMixin, Base):
    """设备 IP 绑定：带有效期的历史关系，支持设备更换 IP 的可追溯。"""

    __tablename__ = "device_ips"
    __table_args__ = (
        CheckConstraint("binding_status IN ('ACTIVE','RELEASED')", name="binding_status"),
        CheckConstraint("valid_to IS NULL OR valid_to > valid_from", name="validity_range"),
        ExcludeConstraint(
            ("ip_address", "="),
            (text("tstzrange(valid_from, coalesce(valid_to, 'infinity'::timestamptz), '[)')"), "&&"),
            using="gist",
            name="ex_device_ips_binding_overlap",
        ),
        Index("ix_device_ips_ip_address", "ip_address"),
    )

    device_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subnet_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("subnets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ip_address: Mapped[str] = mapped_column(INET, nullable=False)
    binding_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="ACTIVE", server_default="ACTIVE"
    )
    valid_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
