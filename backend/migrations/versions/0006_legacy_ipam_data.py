"""旧 public 数据迁移到 org/site/asset/ipam schema

Revision ID: 0006_legacy_ipam_data
Revises: 0005_ipam_topology
Create Date: 2026-12-18

迁移策略见设计文档 §13：不删除旧表、保留原 UUID、幂等可重复执行。
迁移逻辑集中在 app.services.migrations.legacy_ipam，便于独立测试与重跑。
"""

from collections.abc import Sequence

from alembic import op

from app.services.migrations.legacy_ipam import migrate_legacy_ipam

revision: str = "0006_legacy_ipam_data"
down_revision: str | None = "0005_ipam_topology"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    migrate_legacy_ipam(op.get_bind())


def downgrade() -> None:
    # 只清理由迁移写入的新表数据，旧表数据保持不变
    op.execute("DELETE FROM ipam.ip_history")
    op.execute("DELETE FROM ipam.ip_bindings")
    op.execute("DELETE FROM ipam.ip_addresses")
    op.execute("DELETE FROM ipam.prefixes")
    op.execute("DELETE FROM ipam.vlans")
    op.execute("DELETE FROM ipam.address_pools")
    op.execute("DELETE FROM ipam.network_domains")
    op.execute("DELETE FROM topology.links")
    op.execute("DELETE FROM topology.interfaces")
    op.execute("DELETE FROM asset.asset_lifecycle_events")
    op.execute("DELETE FROM asset.assets")
    op.execute("DELETE FROM asset.device_models")
    op.execute("DELETE FROM asset.asset_categories")
    op.execute("DELETE FROM site.sites")
    op.execute("DELETE FROM org.regions")
    op.execute("DELETE FROM org.organizations")
