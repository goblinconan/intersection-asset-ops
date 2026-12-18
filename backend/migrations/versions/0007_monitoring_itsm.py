"""监控、告警与工单运维：monitoring / itsm 两个 schema 与 6 张表

Revision ID: 0007_monitoring_itsm
Revises: 0006_legacy_ipam_data
Create Date: 2026-12-18

设计要点（设计文档 §5.6/§5.7）：
- 监控源与资产映射分离，同一资产在同一监控源下只能映射一次；
- 状态快照只追加不改写，按资产与采集时间建索引；
- 告警以（监控源, 外部告警号）唯一，重复上报走幂等更新；
- 一个告警只允许转一次工单，转单同时生成事件记录；
- 工单状态机见 app.models.itsm.WORK_ORDER_TRANSITIONS，关闭必须填写处理结果。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision: str = "0007_monitoring_itsm"
down_revision: str | None = "0006_legacy_ipam_data"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    for schema in ("monitoring", "itsm"):
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")

    # ===== monitoring：监控源、资产映射、状态快照、告警 =====
    op.create_table(
        "monitor_sources",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("source_type", sa.String(20), nullable=False),
        sa.Column("endpoint", sa.String(500), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("source_type IN ('ZABBIX','LIBRENMS','SNMP','MANUAL')", name="source_type"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        schema="monitoring",
    )

    op.create_table(
        "asset_mappings",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("source_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("external_id", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["monitoring.monitor_sources.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("source_id", "external_id", name="uq_monitoring_asset_mappings_source_external"),
        sa.UniqueConstraint("asset_id", "source_id", name="uq_monitoring_asset_mappings_asset_source"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        schema="monitoring",
    )
    op.create_index(
        "ix_asset_mappings_asset_id", "asset_mappings", ["asset_id"], schema="monitoring"
    )
    op.create_index(
        "ix_asset_mappings_source_id", "asset_mappings", ["source_id"], schema="monitoring"
    )

    op.create_table(
        "status_snapshots",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("source_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("message", sa.String(500), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["monitoring.monitor_sources.id"], ondelete="CASCADE"),
        sa.CheckConstraint("state IN ('ONLINE','OFFLINE','UNKNOWN')", name="state"),
        sa.CheckConstraint("latency_ms IS NULL OR latency_ms >= 0", name="latency_ms"),
        schema="monitoring",
    )
    op.create_index(
        "ix_status_snapshots_asset_checked",
        "status_snapshots",
        ["asset_id", "checked_at"],
        schema="monitoring",
    )
    op.create_index(
        "ix_status_snapshots_source_id", "status_snapshots", ["source_id"], schema="monitoring"
    )

    op.create_table(
        "alerts",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("source_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("external_id", sa.String(200), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="MEDIUM"),
        sa.Column("status", sa.String(20), nullable=False, server_default="OPEN"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by", sa.String(100), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["source_id"], ["monitoring.monitor_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("source_id", "external_id", name="uq_monitoring_alerts_source_external"),
        sa.CheckConstraint("severity IN ('CRITICAL','HIGH','MEDIUM','LOW','INFO')", name="severity"),
        sa.CheckConstraint(
            "status IN ('OPEN','ACKNOWLEDGED','RESOLVED','CLOSED')", name="status"
        ),
        schema="monitoring",
    )
    op.create_index("ix_alerts_asset_id", "alerts", ["asset_id"], schema="monitoring")
    op.create_index("ix_alerts_status", "alerts", ["status"], schema="monitoring")
    op.create_index("ix_alerts_source_id", "alerts", ["source_id"], schema="monitoring")

    # ===== itsm：工单与事件 =====
    op.create_table(
        "work_orders",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("asset_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("alert_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("work_order_type", sa.String(20), nullable=False, server_default="FAULT"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("priority", sa.String(10), nullable=False, server_default="MEDIUM"),
        sa.Column("status", sa.String(20), nullable=False, server_default="OPEN"),
        sa.Column("assignee", sa.String(100), nullable=True),
        sa.Column("reporter", sa.String(100), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["alert_id"], ["monitoring.alerts.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("alert_id", name="uq_itsm_work_orders_alert_id"),
        sa.CheckConstraint(
            "work_order_type IN ('FAULT','MAINTENANCE','SERVICE_REQUEST','INSPECTION')",
            name="work_order_type",
        ),
        sa.CheckConstraint("priority IN ('LOW','MEDIUM','HIGH','URGENT')", name="priority"),
        sa.CheckConstraint(
            "status IN ('OPEN','ASSIGNED','IN_PROGRESS','PENDING_VERIFY','CLOSED','CANCELLED')",
            name="status",
        ),
        schema="itsm",
    )
    op.create_index("ix_work_orders_asset_id", "work_orders", ["asset_id"], schema="itsm")
    op.create_index("ix_work_orders_status", "work_orders", ["status"], schema="itsm")

    op.create_table(
        "incidents",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("alert_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("work_order_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=True),
        sa.Column("impact", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="OPEN"),
        *_timestamps(),
        sa.ForeignKeyConstraint(["alert_id"], ["monitoring.alerts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["work_order_id"], ["itsm.work_orders.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("alert_id", name="uq_itsm_incidents_alert_id"),
        sa.CheckConstraint(
            "status IN ('OPEN','INVESTIGATING','RESOLVED','CLOSED')", name="status"
        ),
        schema="itsm",
    )
    op.create_index(
        "ix_incidents_work_order_id", "incidents", ["work_order_id"], schema="itsm"
    )


def downgrade() -> None:
    op.drop_table("incidents", schema="itsm")
    op.drop_table("work_orders", schema="itsm")
    op.drop_table("alerts", schema="monitoring")
    op.drop_table("status_snapshots", schema="monitoring")
    op.drop_table("asset_mappings", schema="monitoring")
    op.drop_table("monitor_sources", schema="monitoring")
