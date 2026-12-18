"""现场巡检（inspection schema）：巡检计划、巡检任务与检查项。

巡检只做现场登记与异常上报，不包含任何设备控制能力：
- 计划维护检查项清单，任务从计划实例化检查项；
- 任务状态机 PLANNED → IN_PROGRESS → COMPLETED，PLANNED/IN_PROGRESS 可取消；
- 巡检结果由检查项汇总：存在异常项即为 ABNORMAL，否则 NORMAL；
- 异常可选择转运维工单，复用 itsm.work_orders 的工单闭环。
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

INSPECTION_SCOPE_TYPES = ("GENERAL", "SITE", "ASSET")
INSPECTION_TASK_STATUSES = ("PLANNED", "IN_PROGRESS", "COMPLETED", "CANCELLED")
INSPECTION_TASK_RESULTS = ("NORMAL", "ABNORMAL")
INSPECTION_ITEM_RESULTS = ("PENDING", "OK", "ABNORMAL", "SKIPPED")

INSPECTION_TASK_TRANSITIONS: dict[str, frozenset[str]] = {
    "PLANNED": frozenset({"IN_PROGRESS", "CANCELLED"}),
    "IN_PROGRESS": frozenset({"COMPLETED", "CANCELLED"}),
    "COMPLETED": frozenset(),
    "CANCELLED": frozenset(),
}


class InspectionPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """巡检计划：检查项清单与周期，作为任务实例化的模板。"""

    __tablename__ = "inspection_plans"
    __table_args__ = (
        UniqueConstraint("code", name="uq_inspection_plans_code"),
        CheckConstraint("scope_type IN ('GENERAL','SITE','ASSET')", name="scope_type"),
        CheckConstraint("interval_days BETWEEN 1 AND 365", name="interval_days"),
        {"schema": "inspection"},
    )

    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="GENERAL", server_default="GENERAL"
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("site.sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default=text("30"))
    # 检查项清单：[{"key": "...", "label": "...", "required": true}]
    checklist: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))


class InspectionTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """巡检任务：一次现场巡检的执行实例。"""

    __tablename__ = "inspection_tasks"
    __table_args__ = (
        UniqueConstraint("code", name="uq_inspection_tasks_code"),
        CheckConstraint("status IN ('PLANNED','IN_PROGRESS','COMPLETED','CANCELLED')", name="status"),
        CheckConstraint("result IS NULL OR result IN ('NORMAL','ABNORMAL')", name="result"),
        {"schema": "inspection"},
    )

    code: Mapped[str] = mapped_column(String(40), nullable=False)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inspection.inspection_plans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("site.sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assignee: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PLANNED", server_default="PLANNED", index=True
    )
    result: Mapped[str | None] = mapped_column(String(20), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 异常转工单后回填，一个任务最多关联一张工单
    work_order_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("itsm.work_orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by: Mapped[str | None] = mapped_column(String(100), nullable=True)


class InspectionItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """巡检检查项：从计划清单实例化，记录现场判定与备注。"""

    __tablename__ = "inspection_items"
    __table_args__ = (
        UniqueConstraint("task_id", "item_key", name="uq_inspection_items_task_id_item_key"),
        CheckConstraint("result IN ('PENDING','OK','ABNORMAL','SKIPPED')", name="result"),
        {"schema": "inspection"},
    )

    task_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inspection.inspection_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_key: Mapped[str] = mapped_column(String(50), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    # 展示顺序：沿用计划清单顺序
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    result: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PENDING", server_default="PENDING"
    )
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
