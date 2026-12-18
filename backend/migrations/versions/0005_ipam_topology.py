"""网络资源与拓扑：ipam / topology 两个 schema 与 9 张表

Revision ID: 0005_ipam_topology
Revises: 0004_asset_audit_ops
Create Date: 2026-12-18

设计要点（设计文档 §5.3/§5.4）：
- 地址池在同一网络域内不得重叠，网段默认全局不得重叠（GiST 排他约束）；
- VLAN 在同一网络域内唯一，不同网络域允许复用；
- IP 绑定保留历史，同一 IP 同一时间段只允许一条有效绑定；
- 资产统一通过 asset.assets.id 关联，接口与链路放在 topology schema。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import CIDR, INET
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision: str = "0005_ipam_topology"
down_revision: str | None = "0004_asset_audit_ops"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    for schema in ("ipam", "topology"):
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")

    # ===== ipam：网络域、地址池、VLAN、网段 =====
    op.create_table(
        "network_domains",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        schema="ipam",
    )

    op.create_table(
        "address_pools",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("network_domain_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("cidr", CIDR(), nullable=False),
        sa.Column("prefix_length", sa.SmallInteger(), nullable=False),
        sa.Column("address_family", sa.SmallInteger(), nullable=False, server_default=sa.text("4")),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('ACTIVE','RESERVED','DISABLED')", name="status"),
        sa.CheckConstraint("prefix_length BETWEEN 8 AND 30", name="prefix_length"),
        sa.CheckConstraint("address_family = 4", name="address_family"),
        sa.ForeignKeyConstraint(["network_domain_id"], ["ipam.network_domains.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("network_domain_id", "code", name="uq_ipam_address_pools_domain_code"),
        schema="ipam",
    )
    op.create_index("ix_address_pools_network_domain_id", "address_pools", ["network_domain_id"], schema="ipam")
    op.execute(
        "ALTER TABLE ipam.address_pools ADD CONSTRAINT ex_ipam_address_pools_cidr_overlap "
        "EXCLUDE USING gist (network_domain_id WITH =, cidr inet_ops WITH &&) "
        "WHERE (status <> 'DISABLED')"
    )

    op.create_table(
        "vlans",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("network_domain_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("vlan_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="AVAILABLE"),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["network_domain_id"], ["ipam.network_domains.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("network_domain_id", "vlan_id", name="uq_ipam_vlans_domain_vlan_id"),
        sa.CheckConstraint("vlan_id BETWEEN 1 AND 4094", name="vlan_id_range"),
        sa.CheckConstraint("status IN ('AVAILABLE','IN_USE','RESERVED','DISABLED')", name="status"),
        schema="ipam",
    )
    op.create_index("ix_vlans_network_domain_id", "vlans", ["network_domain_id"], schema="ipam")

    op.create_table(
        "prefixes",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(80), nullable=True, unique=True),
        sa.Column("pool_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("vlan_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("site_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("parent_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("prefix", CIDR(), nullable=False),
        sa.Column("prefix_length", sa.SmallInteger(), nullable=False),
        sa.Column("role", sa.String(10), nullable=False, server_default="PRIMARY"),
        sa.Column("sequence", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("gateway", INET(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="PLANNED"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("prefix_length BETWEEN 8 AND 30", name="prefix_length"),
        sa.CheckConstraint("role IN ('PRIMARY','SUB')", name="role"),
        sa.CheckConstraint("sequence >= 0", name="sequence"),
        sa.CheckConstraint("status IN ('PLANNED','PENDING_NETWORK','ACTIVE','DISABLED')", name="status"),
        sa.ForeignKeyConstraint(["pool_id"], ["ipam.address_pools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["vlan_id"], ["ipam.vlans.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["site.sites.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["parent_id"], ["ipam.prefixes.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "pool_id", "site_id", "role", "sequence", name="uq_ipam_prefixes_pool_site_role_sequence"
        ),
        schema="ipam",
    )
    op.create_index("ix_prefixes_pool_id", "prefixes", ["pool_id"], schema="ipam")
    op.create_index("ix_prefixes_vlan_id", "prefixes", ["vlan_id"], schema="ipam")
    op.create_index("ix_prefixes_site_id", "prefixes", ["site_id"], schema="ipam")
    op.create_index("ix_prefixes_parent_id", "prefixes", ["parent_id"], schema="ipam")
    op.execute(
        "ALTER TABLE ipam.prefixes ADD CONSTRAINT ex_ipam_prefixes_cidr_overlap "
        "EXCLUDE USING gist (prefix inet_ops WITH &&) WHERE (status <> 'DISABLED')"
    )

    # ===== topology：接口与链路 =====
    op.create_table(
        "interfaces",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("mac", sa.String(32), nullable=True),
        sa.Column("speed_mbps", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="UP"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("asset_id", "name", name="uq_topology_interfaces_asset_name"),
        sa.CheckConstraint("status IN ('UP','DOWN','DISABLED')", name="status"),
        schema="topology",
    )
    op.create_index("ix_interfaces_asset_id", "interfaces", ["asset_id"], schema="topology")

    op.create_table(
        "links",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("a_interface_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("b_interface_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PLANNED"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["a_interface_id"], ["topology.interfaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["b_interface_id"], ["topology.interfaces.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("a_interface_id", "b_interface_id", name="uq_topology_links_pair"),
        sa.CheckConstraint("a_interface_id <> b_interface_id", name="distinct_interfaces"),
        sa.CheckConstraint("status IN ('PLANNED','UP','DOWN','DISABLED')", name="status"),
        schema="topology",
    )
    op.create_index("ix_links_a_interface_id", "links", ["a_interface_id"], schema="topology")
    op.create_index("ix_links_b_interface_id", "links", ["b_interface_id"], schema="topology")

    # ===== ipam：IP 地址、绑定与历史 =====
    op.create_table(
        "ip_addresses",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("prefix_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("address", INET(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="AVAILABLE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["prefix_id"], ["ipam.prefixes.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("prefix_id", "address", name="uq_ipam_ip_addresses_prefix_address"),
        sa.CheckConstraint("status IN ('AVAILABLE','RESERVED','ASSIGNED','RELEASED')", name="status"),
        schema="ipam",
    )
    op.create_index("ix_ip_addresses_prefix_id", "ip_addresses", ["prefix_id"], schema="ipam")

    op.create_table(
        "ip_bindings",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("ip_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("interface_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("bound_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["ip_id"], ["ipam.ip_addresses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["interface_id"], ["topology.interfaces.id"], ondelete="SET NULL"),
        sa.CheckConstraint("status IN ('ACTIVE','RELEASED')", name="status"),
        sa.CheckConstraint("released_at IS NULL OR released_at > bound_at", name="validity_range"),
        schema="ipam",
    )
    op.create_index("ix_ipam_ip_bindings_ip_id", "ip_bindings", ["ip_id"], schema="ipam")
    op.create_index("ix_ip_bindings_asset_id", "ip_bindings", ["asset_id"], schema="ipam")
    op.execute(
        "ALTER TABLE ipam.ip_bindings ADD CONSTRAINT ex_ipam_ip_bindings_overlap "
        "EXCLUDE USING gist (ip_id WITH =, "
        "tstzrange(bound_at, coalesce(released_at, 'infinity'::timestamptz), '[)') WITH &&)"
    )

    op.create_table(
        "ip_history",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("ip_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("old_asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("new_asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("operator", sa.String(100), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("note", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["ip_id"], ["ipam.ip_addresses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["old_asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["new_asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.CheckConstraint("action IN ('BIND','UNBIND','REBIND')", name="action"),
        schema="ipam",
    )
    op.create_index("ix_ip_history_ip_id", "ip_history", ["ip_id"], schema="ipam")


def downgrade() -> None:
    op.drop_table("ip_history", schema="ipam")
    op.drop_table("ip_bindings", schema="ipam")
    op.drop_table("ip_addresses", schema="ipam")
    op.drop_table("links", schema="topology")
    op.drop_table("interfaces", schema="topology")
    op.drop_table("prefixes", schema="ipam")
    op.drop_table("vlans", schema="ipam")
    op.drop_table("address_pools", schema="ipam")
    op.drop_table("network_domains", schema="ipam")
    for schema in ("topology", "ipam"):
        op.execute(f"DROP SCHEMA IF EXISTS {schema}")
