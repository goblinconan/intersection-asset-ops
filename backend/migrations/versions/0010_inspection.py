"""现场巡检：巡检计划、任务与检查项

Revision ID: 0010_inspection
Revises: 0009_ai_insights
Create Date: 2026-12-18

设计要点（设计文档 §5.8）：
- 巡检计划维护检查项清单与周期，任务实例化检查项后现场逐项判定；
- 任务状态机 PLANNED → IN_PROGRESS → COMPLETED，开始前与进行中可取消；
- 巡检结果由检查项汇总，存在异常项即为 ABNORMAL，可转 itsm 工单；
- 巡检只登记现场结果，不包含任何设备控制或自动执行字段。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision: str = "0010_inspection"
down_revision: str | None = "0009_ai_insights"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS inspection")

    op.create_table(
        "inspection_plans",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("scope_type", sa.String(20), nullable=False, server_default="GENERAL"),
        sa.Column("site_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("interval_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("checklist", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        *_timestamps(),
        sa.ForeignKeyConstraint(["site_id"], ["site.sites.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("code", name="uq_inspection_plans_code"),
        sa.CheckConstraint("scope_type IN ('GENERAL','SITE','ASSET')", name="scope_type"),
        sa.CheckConstraint("interval_days BETWEEN 1 AND 365", name="interval_days"),
        schema="inspection",
    )
    op.create_index("ix_inspection_plans_site_id", "inspection_plans", ["site_id"], schema="inspection")
    op.create_index("ix_inspection_plans_asset_id", "inspection_plans", ["asset_id"], schema="inspection")

    op.create_table(
        "inspection_tasks",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("plan_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("site_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("assignee", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="PLANNED"),
        sa.Column("result", sa.String(20), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("work_order_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["plan_id"], ["inspection.inspection_plans.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["site.sites.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["work_order_id"], ["itsm.work_orders.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("code", name="uq_inspection_tasks_code"),
        sa.CheckConstraint("status IN ('PLANNED','IN_PROGRESS','COMPLETED','CANCELLED')", name="status"),
        sa.CheckConstraint("result IS NULL OR result IN ('NORMAL','ABNORMAL')", name="result"),
        schema="inspection",
    )
    op.create_index("ix_inspection_tasks_plan_id", "inspection_tasks", ["plan_id"], schema="inspection")
    op.create_index("ix_inspection_tasks_site_id", "inspection_tasks", ["site_id"], schema="inspection")
    op.create_index("ix_inspection_tasks_asset_id", "inspection_tasks", ["asset_id"], schema="inspection")
    op.create_index("ix_inspection_tasks_assignee", "inspection_tasks", ["assignee"], schema="inspection")
    op.create_index("ix_inspection_tasks_status", "inspection_tasks", ["status"], schema="inspection")
    op.create_index(
        "ix_inspection_tasks_work_order_id",
        "inspection_tasks",
        ["work_order_id"],
        schema="inspection",
    )

    op.create_table(
        "inspection_items",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("item_key", sa.String(50), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("result", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("remark", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["task_id"], ["inspection.inspection_tasks.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("task_id", "item_key", name="uq_inspection_items_task_id_item_key"),
        sa.CheckConstraint("result IN ('PENDING','OK','ABNORMAL','SKIPPED')", name="result"),
        schema="inspection",
    )
    op.create_index("ix_inspection_items_task_id", "inspection_items", ["task_id"], schema="inspection")


def downgrade() -> None:
    op.drop_table("inspection_items", schema="inspection")
    op.drop_table("inspection_tasks", schema="inspection")
    op.drop_table("inspection_plans", schema="inspection")
