"""自动化（automation schema）：执行模板与审批执行记录。

安全约束：平台只记录申请、审批与执行结果，不直接控制设备；
执行必须先审批通过，再由运维人员登记开始与结果。
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

AUTOMATION_ACTION_TYPES = ("CONFIG_PUSH", "SCRIPT", "PATCH_UPGRADE", "HEALTH_CHECK")
AUTOMATION_RISK_LEVELS = ("LOW", "MEDIUM", "HIGH")
AUTOMATION_EXECUTION_STATUSES = (
    "PENDING_APPROVAL",
    "APPROVED",
    "REJECTED",
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "CANCELLED",
)

EXECUTION_TRANSITIONS: dict[str, frozenset[str]] = {
    "PENDING_APPROVAL": frozenset({"APPROVED", "REJECTED", "CANCELLED"}),
    "APPROVED": frozenset({"RUNNING", "CANCELLED"}),
    "RUNNING": frozenset({"SUCCEEDED", "FAILED"}),
    "REJECTED": frozenset(),
    "SUCCEEDED": frozenset(),
    "FAILED": frozenset(),
    "CANCELLED": frozenset(),
}


class AutomationTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """自动化模板：描述一次配置下发、脚本、升级或巡检动作。"""

    __tablename__ = "automation_templates"
    __table_args__ = (
        CheckConstraint(
            "action_type IN ('CONFIG_PUSH','SCRIPT','PATCH_UPGRADE','HEALTH_CHECK')",
            name="action_type",
        ),
        CheckConstraint("risk_level IN ('LOW','MEDIUM','HIGH')", name="risk_level"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status"),
        {"schema": "automation"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    action_type: Mapped[str] = mapped_column(String(30), nullable=False)
    risk_level: Mapped[str] = mapped_column(
        String(10), nullable=False, default="MEDIUM", server_default="MEDIUM"
    )
    target_scope: Mapped[str | None] = mapped_column(String(200), nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="ACTIVE", server_default="ACTIVE"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class AutomationExecution(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """自动化执行申请：审批通过后由运维登记执行与结果。"""

    __tablename__ = "automation_executions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING_APPROVAL','APPROVED','REJECTED','RUNNING','SUCCEEDED','FAILED','CANCELLED')",
            name="status",
        ),
        {"schema": "automation"},
    )

    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("automation.automation_templates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    parameters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="PENDING_APPROVAL",
        server_default="PENDING_APPROVAL",
        index=True,
    )
    requested_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
