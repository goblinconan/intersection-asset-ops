"""扩展审计操作类型：支持资产状态迁移、领用与归还

Revision ID: 0004_asset_audit_ops
Revises: 0003_asset_master
Create Date: 2026-12-18

资产台账的状态迁移、领用与归还都需要审计留痕，原有 operation_type 约束只允许
基础增删改类型，这里补充 TRANSITION / ASSIGN / RETURN 三类。
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_asset_audit_ops"
down_revision: str | None = "0003_asset_master"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_TYPES = "'CREATE','UPDATE','DELETE','EXPAND','IMPORT','EXPORT','APPROVE','LOGIN','LOGOUT'"
NEW_TYPES = f"{OLD_TYPES},'TRANSITION','ASSIGN','RETURN'"


def _replace(operation_types: str) -> None:
    op.drop_constraint(op.f("ck_audit_logs_operation_type"), "audit_logs", type_="check")
    op.create_check_constraint(
        "operation_type", "audit_logs", f"operation_type IN ({operation_types})"
    )


def upgrade() -> None:
    _replace(NEW_TYPES)


def downgrade() -> None:
    _replace(OLD_TYPES)
