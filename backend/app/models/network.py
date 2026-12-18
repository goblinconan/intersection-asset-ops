"""网络资源：网络域、地址池、VLAN、路口网络、地址段、保留地址。

数据库层冲突保护：
- 同一网络域内地址池 CIDR 不得重叠（GiST 排他约束）；
- 地址段 CIDR 全局不得重叠（GiST 排他约束，DISABLED 状态除外）；
- VLAN 在同一网络域内唯一，不同网络域可复用。
"""

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    column,
    text,
)
from sqlalchemy.dialects.postgresql import CIDR, INET, ExcludeConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class NetworkDomain(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """网络域：隔离网络（专网）的顶层划分，VLAN 与地址池均按其归属。"""

    __tablename__ = "network_domains"
    __table_args__ = (CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),)

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class IpPool(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """IP 地址资源池：路口地址段只能从所属地址池中划分。"""

    __tablename__ = "ip_pools"
    __table_args__ = (
        UniqueConstraint("network_domain_id", "code", name="uq_ip_pools_network_domain_id_code"),
        CheckConstraint("status IN ('ACTIVE','RESERVED','DISABLED')", name="status"),
        CheckConstraint("prefix_length BETWEEN 8 AND 30", name="prefix_length"),
        CheckConstraint("address_family = 4", name="address_family"),
        ExcludeConstraint(
            (column("network_domain_id"), "="),
            # cidr 默认 opclass 只支持比较运算，网段重叠必须显式使用 inet_ops
            (text("cidr inet_ops"), "&&"),
            using="gist",
            name="ex_ip_pools_cidr_overlap",
            where=text("status <> 'DISABLED'"),
        ),
    )

    network_domain_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("network_domains.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    cidr: Mapped[str] = mapped_column(CIDR, nullable=False)
    prefix_length: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    address_family: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=4, server_default=text("4")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Vlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """VLAN 资源：唯一键为 (network_domain_id, vlan_id)。"""

    __tablename__ = "vlans"
    __table_args__ = (
        UniqueConstraint("network_domain_id", "vlan_id", name="uq_vlans_network_domain_id_vlan_id"),
        CheckConstraint("vlan_id BETWEEN 1 AND 4094", name="vlan_id_range"),
        CheckConstraint("status IN ('AVAILABLE','IN_USE','RESERVED','DISABLED')", name="status"),
    )

    network_domain_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("network_domains.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vlan_id: Mapped[int] = mapped_column(Integer, nullable=False)
    vlan_name: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="AVAILABLE", server_default="AVAILABLE"
    )
    # 锁定后规划调整不得自动改变已实施的 VLAN
    locked: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=text("false"))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class IntersectionNetwork(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """路口网络：一个路口在一个网络域内的逻辑网络，携带唯一 VLAN。"""

    __tablename__ = "intersection_networks"
    __table_args__ = (
        UniqueConstraint(
            "intersection_id", "network_domain_id", name="uq_intersection_networks_intersection_domain"
        ),
        CheckConstraint("status IN ('PLANNED','PENDING_NETWORK','ACTIVE','DISABLED')", name="status"),
    )

    intersection_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("intersections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    network_domain_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("network_domains.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vlan_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("vlans.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PLANNED", server_default="PLANNED"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Subnet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """IP 地址段：PRIMARY 为主地址段，SUB 为后期扩容的补充地址段。

    补充地址段必须独立成行，不得与主地址段合并为更大的 CIDR。
    """

    __tablename__ = "subnets"
    __table_args__ = (
        UniqueConstraint(
            "network_id", "subnet_type", "subnet_sequence", name="uq_subnets_network_type_sequence"
        ),
        CheckConstraint("subnet_type IN ('PRIMARY','SUB')", name="subnet_type"),
        CheckConstraint("subnet_sequence >= 0", name="subnet_sequence"),
        CheckConstraint("prefix_length BETWEEN 8 AND 30", name="prefix_length"),
        CheckConstraint("status IN ('PLANNED','PENDING_NETWORK','ACTIVE','DISABLED')", name="status"),
        CheckConstraint("allocated_count >= 0 AND reserved_count >= 0", name="counters"),
        ExcludeConstraint(
            (text("cidr inet_ops"), "&&"),
            using="gist",
            name="ex_subnets_cidr_overlap",
            where=text("status <> 'DISABLED'"),
        ),
    )

    subnet_code: Mapped[str | None] = mapped_column(String(80), nullable=True, unique=True)
    network_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("intersection_networks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pool_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("ip_pools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    subnet_type: Mapped[str] = mapped_column(
        String(10), nullable=False, default="PRIMARY", server_default="PRIMARY"
    )
    subnet_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    cidr: Mapped[str] = mapped_column(CIDR, nullable=False)
    network_address: Mapped[str] = mapped_column(INET, nullable=False)
    subnet_mask: Mapped[str] = mapped_column(INET, nullable=False)
    prefix_length: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    gateway_ip: Mapped[str] = mapped_column(INET, nullable=False)
    broadcast_address: Mapped[str] = mapped_column(INET, nullable=False)
    usable_start: Mapped[str] = mapped_column(INET, nullable=False)
    usable_end: Mapped[str] = mapped_column(INET, nullable=False)
    total_addresses: Mapped[int] = mapped_column(Integer, nullable=False)
    usable_count: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    reserved_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PLANNED", server_default="PLANNED"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(100), nullable=True)


class IpReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """子网内的保留地址：网关、互联地址、网络设备管理地址等不可自动分配的地址。"""

    __tablename__ = "ip_reservations"
    __table_args__ = (
        UniqueConstraint("subnet_id", "ip_address", name="uq_ip_reservations_subnet_id_ip_address"),
        CheckConstraint("status IN ('RESERVED','RELEASED')", name="status"),
    )

    subnet_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("subnets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ip_address: Mapped[str] = mapped_column(INET, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="RESERVED", server_default="RESERVED"
    )
    created_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
