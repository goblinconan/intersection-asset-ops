"""组织与区域（org schema）。

与既有 public.organizations / public.regions 并存：P1 起新模块以 org schema 为主数据，
旧表随 P2 的 IPAM/资产迁移一并搬迁，迁移完成前不跨 schema 混用。
"""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, String, Text, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class OrgOrganization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """组织机构：数据范围与责任归属的主体。"""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint("org_type IN ('GOV','COMPANY','DEPARTMENT')", name="org_type"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "org"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("org.organizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    org_type: Mapped[str] = mapped_column(String(20), nullable=False, default="GOV", server_default="GOV")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class OrgRegion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """管理区域：路口与资产的区域归属。"""

    __tablename__ = "regions"
    __table_args__ = (
        CheckConstraint("level BETWEEN 1 AND 5", name="level"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "org"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("org.regions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=3, server_default=text("3"))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("org.organizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
