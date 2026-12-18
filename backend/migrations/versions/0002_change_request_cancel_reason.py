"""变更单增加撤销原因

Revision ID: 0002_change_request_cancel
Revises: 0001_initial
Create Date: 2026-12-18

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = '0002_change_request_cancel'
down_revision: str | None = '0001_initial'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('change_requests', sa.Column('cancel_reason', sa.Text(), nullable=True))
    # 兼容 B8 初版把撤销原因写入审批意见的历史数据，迁移后二者各归其位
    op.execute(
        "UPDATE change_requests"
        " SET cancel_reason = substr(review_comment, 6), review_comment = NULL"
        " WHERE status = 'CANCELLED' AND review_comment LIKE '撤销原因：%'"
    )


def downgrade() -> None:
    op.drop_column('change_requests', 'cancel_reason')
