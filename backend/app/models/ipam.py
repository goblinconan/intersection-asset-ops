"""网络资源（ipam schema）：网络域、地址池、VLAN、网段、IP 与绑定历史。

设计要点（设计文档 §5.3/§5.4）：
- 地址池在同一网络域内不得重叠，网段默认全局不得重叠；
- VLAN 在同一网络域内唯一，不同网络域允许复用；
- IP 绑定保留历史，同一 IP 同一时间段只允许一条有效绑定；
- 资产通过 asset.assets.id 关联，不再重复建模设备。
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    column,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CIDR, INET, ExcludeConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

IPAM_POOL_STATUSES = ("ACTIVE", "RESERVED", "DISABLED")
IPAM_VLAN_STATUSES = ("AVAILABLE", "IN_USE", "RESERVED", "DISABLED")
IPAM_PREFIX_ROLES = ("PRIMARY", "SUB")
IPAM_PREFIX_STATUSES = ("PLANNED", "PENDING_NETWORK", "ACTIVE", "DISABLED")
IPAM_ADDRESS_STATUSES = ("AVAILABLE", "RESERVED", "ASSIGNED", "RELEASED")
IPAM_BINDING_STATUSES = ("ACTIVE", "RELEASED")
IPAM_HISTORY_ACTIONS = ("BIND", "UNBIND", "REBIND")


class IpamNetworkDomain(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """网络域：专网隔离的顶层划分。"""

    __tablename__ = "network_domains"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "ipam"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class IpamAddressPool(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """地址池：同一网络域内 CIDR 不得重叠。"""

    __tablename__ = "address_pools"
    __table_args__ = (
        UniqueConstraint("network_domain_id", "code", name="uq_ipam_address_pools_domain_code"),
        CheckConstraint("status IN ('ACTIVE','RESERVED','DISABLED')", name="status"),
        CheckConstraint("prefix_length BETWEEN 8 AND 30", name="prefix_length"),
        CheckConstraint("address_family = 4", name="address_family"),
        ExcludeConstraint(
            (column("network_domain_id"), "="),
            (text("cidr inet_ops"), "&&"),
            using="gist",
            name="ex_ipam_address_pools_cidr_overlap",
            where=text("status <> 'DISABLED'"),
        ),
        {"schema": "ipam"},
    )

    network_domain_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ipam.network_domains.id", ondelete="RESTRICT"),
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


class IpamVlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """VLAN：同一网络域内 VLAN ID 唯一。"""

    __tablename__ = "vlans"
    __table_args__ = (
        UniqueConstraint("network_domain_id", "vlan_id", name="uq_ipam_vlans_domain_vlan_id"),
        CheckConstraint("vlan_id BETWEEN 1 AND 4094", name="vlan_id_range"),
        CheckConstraint("status IN ('AVAILABLE','IN_USE','RESERVED','DISABLED')", name="status"),
        {"schema": "ipam"},
    )

    network_domain_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ipam.network_domains.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vlan_id: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="AVAILABLE", server_default="AVAILABLE"
    )
    locked: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=text("false"))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class IpamPrefix(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """网段：PRIMARY 为主网段，SUB 为扩容网段，默认全局不得重叠。"""

    __tablename__ = "prefixes"
    __table_args__ = (
        UniqueConstraint(
            "pool_id", "site_id", "role", "sequence", name="uq_ipam_prefixes_pool_site_role_sequence"
        ),
        CheckConstraint("prefix_length BETWEEN 8 AND 30", name="prefix_length"),
        CheckConstraint("role IN ('PRIMARY','SUB')", name="role"),
        CheckConstraint("sequence >= 0", name="sequence"),
        CheckConstraint("status IN ('PLANNED','PENDING_NETWORK','ACTIVE','DISABLED')", name="status"),
        ExcludeConstraint(
            (text("prefix inet_ops"), "&&"),
            using="gist",
            name="ex_ipam_prefixes_cidr_overlap",
            where=text("status <> 'DISABLED'"),
        ),
        {"schema": "ipam"},
    )

    code: Mapped[str | None] = mapped_column(String(80), nullable=True, unique=True)
    pool_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ipam.address_pools.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vlan_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ipam.vlans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("site.sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ipam.prefixes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    prefix: Mapped[str] = mapped_column(CIDR, nullable=False)
    prefix_length: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="PRIMARY", server_default="PRIMARY")
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    gateway: Mapped[str | None] = mapped_column(INET, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PLANNED", server_default="PLANNED"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class IpamIpAddress(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """IP 地址：以网段 + 地址唯一。"""

    __tablename__ = "ip_addresses"
    __table_args__ = (
        UniqueConstraint("prefix_id", "address", name="uq_ipam_ip_addresses_prefix_address"),
        CheckConstraint("status IN ('AVAILABLE','RESERVED','ASSIGNED','RELEASED')", name="status"),
        {"schema": "ipam"},
    )

    prefix_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ipam.prefixes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    address: Mapped[str] = mapped_column(INET, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="AVAILABLE", server_default="AVAILABLE"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class IpamIpBinding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """IP 与资产/接口的绑定：保留有效期，同一 IP 不允许重叠绑定。"""

    __tablename__ = "ip_bindings"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE','RELEASED')", name="status"),
        CheckConstraint("released_at IS NULL OR released_at > bound_at", name="validity_range"),
        ExcludeConstraint(
            ("ip_id", "="),
            (text("tstzrange(bound_at, coalesce(released_at, 'infinity'::timestamptz), '[)')"), "&&"),
            using="gist",
            name="ex_ipam_ip_bindings_overlap",
        ),
        Index("ix_ipam_ip_bindings_ip_id", "ip_id", unique=False),
        {"schema": "ipam"},
    )

    ip_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ipam.ip_addresses.id", ondelete="CASCADE"),
        nullable=False,
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    interface_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("topology.interfaces.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    bound_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class IpamIpHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """IP 绑定历史：绑定、解绑与改绑的追溯记录。"""

    __tablename__ = "ip_history"
    __table_args__ = (
        CheckConstraint("action IN ('BIND','UNBIND','REBIND')", name="action"),
        {"schema": "ipam"},
    )

    ip_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ipam.ip_addresses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    old_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
    )
    new_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    operator: Mapped[str | None] = mapped_column(String(100), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
