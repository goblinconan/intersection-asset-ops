"""资产主数据：org / site / asset 三个 schema 与 10 张表

Revision ID: 0003_asset_master
Revises: 0002_change_request_cancel
Create Date: 2026-12-18

设计要点：
- 新模块使用独立 schema，与既有 public 表并存；旧 public 表的迁移在 P2/P3 分批进行。
- 资产主数据统一以 asset.assets.id 作为 asset_id，IPAM、拓扑、监控等模块通过它关联。
- 资产状态机与生命周期事件分表存储，状态变更必须留痕。
- 约束与索引命名统一交给 app.db.NAMING_CONVENTION，迁移内只给出语义名，避免重复前缀。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision: str = "0003_asset_master"
down_revision: str | None = "0002_change_request_cancel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    for schema in ("org", "site", "asset"):
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")

    # ===== org：组织与区域 =====
    op.create_table(
        "organizations",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("parent_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("org_type", sa.String(20), nullable=False, server_default="GOV"),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("org_type IN ('GOV','COMPANY','DEPARTMENT')", name="org_type"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["org.organizations.id"], ondelete="SET NULL",
        ),
        schema="org",
    )
    op.create_index("ix_organizations_parent_id", "organizations", ["parent_id"], schema="org")

    op.create_table(
        "regions",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("parent_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("level", sa.SmallInteger(), nullable=False, server_default=sa.text("3")),
        sa.Column("organization_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("level BETWEEN 1 AND 5", name="level"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["org.regions.id"], ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["org.organizations.id"], ondelete="SET NULL",
        ),
        schema="org",
    )
    op.create_index("ix_regions_name", "regions", ["name"], schema="org")
    op.create_index("ix_regions_parent_id", "regions", ["parent_id"], schema="org")
    op.create_index("ix_regions_organization_id", "regions", ["organization_id"], schema="org")

    # ===== site：路口、机房、机柜 =====
    op.create_table(
        "sites",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("region_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("organization_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("address", sa.String(300), nullable=True),
        sa.Column("longitude", sa.Numeric(10, 6), nullable=True),
        sa.Column("latitude", sa.Numeric(10, 6), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="PLANNING"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('PLANNING','ACTIVE','SUSPENDED','DISABLED')", name="status"
        ),
        sa.CheckConstraint(
            "longitude IS NULL OR (longitude BETWEEN -180 AND 180)", name="longitude"
        ),
        sa.CheckConstraint(
            "latitude IS NULL OR (latitude BETWEEN -90 AND 90)", name="latitude"
        ),
        sa.ForeignKeyConstraint(["region_id"], ["org.regions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["org.organizations.id"], ondelete="SET NULL"
        ),
        schema="site",
    )
    op.create_index("ix_sites_name", "sites", ["name"], schema="site")
    op.create_index("ix_sites_region_id", "sites", ["region_id"], schema="site")
    op.create_index("ix_sites_organization_id", "sites", ["organization_id"], schema="site")

    op.create_table(
        "rooms",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("site_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("room_code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=True),
        sa.Column("floor", sa.String(30), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        sa.ForeignKeyConstraint(["site_id"], ["site.sites.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("site_id", "room_code", name="uq_site_rooms_site_id_room_code"),
        schema="site",
    )
    op.create_index("ix_rooms_site_id", "rooms", ["site_id"], schema="site")

    op.create_table(
        "racks",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("room_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("rack_code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=True),
        sa.Column("u_height", sa.Integer(), nullable=False, server_default=sa.text("42")),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("u_height BETWEEN 1 AND 60", name="u_height"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        sa.ForeignKeyConstraint(["room_id"], ["site.rooms.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("room_id", "rack_code", name="uq_site_racks_room_id_rack_code"),
        schema="site",
    )
    op.create_index("ix_racks_room_id", "racks", ["room_id"], schema="site")

    # ===== asset：分类、型号、资产主表、生命周期、归属 =====
    op.create_table(
        "asset_categories",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("parent_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["asset.asset_categories.id"], ondelete="SET NULL"
        ),
        schema="asset",
    )
    op.create_index("ix_asset_categories_parent_id", "asset_categories", ["parent_id"], schema="asset")

    op.create_table(
        "device_models",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("vendor", sa.String(100), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("category_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["category_id"], ["asset.asset_categories.id"], ondelete="SET NULL"
        ),
        sa.UniqueConstraint("vendor", "model", name="uq_asset_device_models_vendor_model"),
        schema="asset",
    )
    op.create_index("ix_device_models_category_id", "device_models", ["category_id"], schema="asset")

    op.create_table(
        "assets",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_no", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("serial_no", sa.String(100), nullable=True),
        sa.Column("category_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("model_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("site_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("room_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("rack_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("organization_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="DRAFT"),
        sa.Column("purchased_at", sa.Date(), nullable=True),
        sa.Column("warranty_end", sa.Date(), nullable=True),
        sa.Column("installed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('DRAFT','REGISTERED','IN_STOCK','ASSIGNED','INSTALLING',"
            "'ACTIVE','MAINTENANCE','RETIRED','DISPOSED')",
            name="status",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["asset.asset_categories.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["model_id"], ["asset.device_models.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["site.sites.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["room_id"], ["site.rooms.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["rack_id"], ["site.racks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["org.organizations.id"], ondelete="SET NULL"
        ),
        schema="asset",
    )
    op.create_index("ix_assets_name", "assets", ["name"], schema="asset")
    op.create_index("ix_assets_serial_no", "assets", ["serial_no"], schema="asset")
    op.create_index("ix_assets_category_id", "assets", ["category_id"], schema="asset")
    op.create_index("ix_assets_model_id", "assets", ["model_id"], schema="asset")
    op.create_index("ix_assets_site_id", "assets", ["site_id"], schema="asset")
    op.create_index("ix_assets_status", "assets", ["status"], schema="asset")
    op.create_index("ix_assets_organization_id", "assets", ["organization_id"], schema="asset")

    op.create_table(
        "asset_lifecycle_events",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(30), nullable=False),
        sa.Column("from_status", sa.String(30), nullable=True),
        sa.Column("to_status", sa.String(30), nullable=True),
        sa.Column("operator", sa.String(100), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        *_timestamps(),
        sa.CheckConstraint(
            "event_type IN ('CREATE','UPDATE','TRANSITION','ASSIGN','RETURN')",
            name="event_type",
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"], ["asset.assets.id"], ondelete="CASCADE"
        ),
        schema="asset",
    )
    op.create_index(
        "ix_asset_lifecycle_events_asset_id", "asset_lifecycle_events", ["asset_id"], schema="asset"
    )

    op.create_table(
        "asset_assignments",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("org_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("custodian", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('ACTIVE','RETURNED')", name="status"),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["org.organizations.id"], ondelete="SET NULL"),
        schema="asset",
    )
    op.create_index("ix_asset_assignments_asset_id", "asset_assignments", ["asset_id"], schema="asset")


def downgrade() -> None:
    op.drop_table("asset_assignments", schema="asset")
    op.drop_table("asset_lifecycle_events", schema="asset")
    op.drop_table("assets", schema="asset")
    op.drop_table("device_models", schema="asset")
    op.drop_table("asset_categories", schema="asset")
    op.drop_table("racks", schema="site")
    op.drop_table("rooms", schema="site")
    op.drop_table("sites", schema="site")
    op.drop_table("regions", schema="org")
    op.drop_table("organizations", schema="org")
    for schema in ("asset", "site", "org"):
        op.execute(f"DROP SCHEMA IF EXISTS {schema}")
