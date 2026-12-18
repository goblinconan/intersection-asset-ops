"""智能辅助：规则引擎建议表

Revision ID: 0009_ai_insights
Revises: 0008_automation_inventory
Create Date: 2026-12-18

设计要点（设计文档 §5.10）：
- 建议由规则引擎生成，保留规则编码、去重键与证据，可解释、可追溯；
- 同一规则与业务对象唯一，重复生成只更新证据与时间，避免刷屏；
- 建议仅有确认与忽略两种人工处置，问题消失后由引擎自动置为已解决；
- 不引入任何设备控制或自动执行字段，AI 能力保持只读。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision: str = "0009_ai_insights"
down_revision: str | None = "0008_automation_inventory"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS ai")

    op.create_table(
        "insight_recommendations",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("rule_code", sa.String(50), nullable=False),
        sa.Column("dedup_key", sa.String(200), nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False, server_default="MEDIUM"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("evidence", JSONB(), nullable=True),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="NEW"),
        sa.Column("handled_by", sa.String(100), nullable=True),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "generated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "rule_code", "dedup_key", name="uq_ai_insight_recommendations_rule_key"
        ),
        sa.CheckConstraint(
            "category IN ('ALERT','DEVICE','INVENTORY','WORK_ORDER')", name="category"
        ),
        sa.CheckConstraint("severity IN ('CRITICAL','HIGH','MEDIUM','LOW')", name="severity"),
        sa.CheckConstraint(
            "status IN ('NEW','ACKNOWLEDGED','DISMISSED','RESOLVED')", name="status"
        ),
        schema="ai",
    )
    op.create_index(
        "ix_insight_recommendations_asset_id",
        "insight_recommendations",
        ["asset_id"],
        schema="ai",
    )
    op.create_index(
        "ix_insight_recommendations_status",
        "insight_recommendations",
        ["status"],
        schema="ai",
    )
    op.create_index(
        "ix_insight_recommendations_generated_at",
        "insight_recommendations",
        ["generated_at"],
        schema="ai",
    )


def downgrade() -> None:
    op.drop_table("insight_recommendations", schema="ai")
