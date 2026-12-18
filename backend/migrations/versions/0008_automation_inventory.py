"""自动化执行与备件库存：automation / inventory 两个 schema 与 6 张表

Revision ID: 0008_automation_inventory
Revises: 0007_monitoring_itsm
Create Date: 2026-12-18

设计要点（设计文档 §5.8/§5.9）：
- 自动化执行必须先申请再审批，审批通过后才允许登记执行，平台不直接控制设备；
- 执行状态机 PENDING_APPROVAL → APPROVED/REJECTED/CANCELLED，APPROVED → RUNNING → SUCCEEDED/FAILED；
- 备件库存按仓库与备件维度唯一，所有出入库以流水记录前后数量，保证可追溯；
- 库存变动可关联工单，便于核算故障处理消耗。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision: str = "0008_automation_inventory"
down_revision: str | None = "0007_monitoring_itsm"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    for schema in ("automation", "inventory"):
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")

    # ===== automation：模板与执行申请 =====
    op.create_table(
        "automation_templates",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("action_type", sa.String(30), nullable=False),
        sa.Column("risk_level", sa.String(10), nullable=False, server_default="MEDIUM"),
        sa.Column("target_scope", sa.String(200), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "action_type IN ('CONFIG_PUSH','SCRIPT','PATCH_UPGRADE','HEALTH_CHECK')",
            name="action_type",
        ),
        sa.CheckConstraint("risk_level IN ('LOW','MEDIUM','HIGH')", name="risk_level"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        schema="automation",
    )

    op.create_table(
        "automation_executions",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("template_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("parameters", JSONB(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="PENDING_APPROVAL"),
        sa.Column("requested_by", sa.String(100), nullable=True),
        sa.Column("approved_by", sa.String(100), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["template_id"], ["automation.automation_templates.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "status IN ('PENDING_APPROVAL','APPROVED','REJECTED','RUNNING','SUCCEEDED','FAILED','CANCELLED')",
            name="status",
        ),
        schema="automation",
    )
    op.create_index(
        "ix_automation_executions_template_id",
        "automation_executions",
        ["template_id"],
        schema="automation",
    )
    op.create_index(
        "ix_automation_executions_asset_id", "automation_executions", ["asset_id"], schema="automation"
    )
    op.create_index(
        "ix_automation_executions_status", "automation_executions", ["status"], schema="automation"
    )

    # ===== inventory：仓库、备件、库存与流水 =====
    op.create_table(
        "warehouses",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("site_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("manager", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["site_id"], ["site.sites.id"], ondelete="SET NULL"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        schema="inventory",
    )
    op.create_index("ix_warehouses_site_id", "warehouses", ["site_id"], schema="inventory")

    op.create_table(
        "spare_parts",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("specification", sa.String(200), nullable=True),
        sa.Column("unit", sa.String(20), nullable=False, server_default="个"),
        sa.Column("min_stock", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("min_stock >= 0", name="min_stock"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        schema="inventory",
    )

    op.create_table(
        "stock_items",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("part_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("warehouse_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("location", sa.String(100), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["part_id"], ["inventory.spare_parts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["inventory.warehouses.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("part_id", "warehouse_id", name="uq_inventory_stock_items_part_warehouse"),
        sa.CheckConstraint("quantity >= 0", name="quantity"),
        schema="inventory",
    )
    op.create_index("ix_stock_items_part_id", "stock_items", ["part_id"], schema="inventory")
    op.create_index("ix_stock_items_warehouse_id", "stock_items", ["warehouse_id"], schema="inventory")

    op.create_table(
        "stock_movements",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("part_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("warehouse_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("movement_type", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("before_quantity", sa.Integer(), nullable=False),
        sa.Column("after_quantity", sa.Integer(), nullable=False),
        sa.Column("work_order_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("operator", sa.String(100), nullable=True),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("remark", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["part_id"], ["inventory.spare_parts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["inventory.warehouses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["work_order_id"], ["itsm.work_orders.id"], ondelete="SET NULL"),
        sa.CheckConstraint("movement_type IN ('INBOUND','OUTBOUND','ADJUST')", name="movement_type"),
        sa.CheckConstraint("quantity > 0", name="quantity"),
        sa.CheckConstraint("before_quantity >= 0", name="before_quantity"),
        sa.CheckConstraint("after_quantity >= 0", name="after_quantity"),
        schema="inventory",
    )
    op.create_index(
        "ix_stock_movements_part_id", "stock_movements", ["part_id"], schema="inventory"
    )
    op.create_index(
        "ix_stock_movements_warehouse_id", "stock_movements", ["warehouse_id"], schema="inventory"
    )
    op.create_index(
        "ix_stock_movements_occurred_at", "stock_movements", ["occurred_at"], schema="inventory"
    )


def downgrade() -> None:
    op.drop_table("stock_movements", schema="inventory")
    op.drop_table("stock_items", schema="inventory")
    op.drop_table("spare_parts", schema="inventory")
    op.drop_table("warehouses", schema="inventory")
    op.drop_table("automation_executions", schema="automation")
    op.drop_table("automation_templates", schema="automation")
