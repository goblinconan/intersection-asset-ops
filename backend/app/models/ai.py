"""智能辅助（ai schema）：规则引擎生成的可解释建议。

安全约束：建议只读分析现有数据，不包含任何设备控制与自动执行能力；
每条建议保留规则编码、证据与处置状态，可追溯到具体资产、告警、备件或工单。
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

RECOMMENDATION_CATEGORIES = ("ALERT", "DEVICE", "INVENTORY", "WORK_ORDER")
RECOMMENDATION_SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
RECOMMENDATION_STATUSES = ("NEW", "ACKNOWLEDGED", "DISMISSED", "RESOLVED")

# 人工处置只允许确认与忽略；RESOLVED 由规则引擎在问题消失后自动回写
RECOMMENDATION_TRANSITIONS: dict[str, frozenset[str]] = {
    "NEW": frozenset({"ACKNOWLEDGED", "DISMISSED"}),
    "ACKNOWLEDGED": frozenset({"DISMISSED"}),
    "DISMISSED": frozenset(),
    "RESOLVED": frozenset(),
}


class InsightRecommendation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """一条可解释建议：同一规则与业务对象唯一，重复生成时更新证据。"""

    __tablename__ = "insight_recommendations"
    __table_args__ = (
        UniqueConstraint(
            "rule_code", "dedup_key", name="uq_ai_insight_recommendations_rule_key"
        ),
        CheckConstraint(
            "category IN ('ALERT','DEVICE','INVENTORY','WORK_ORDER')", name="category"
        ),
        CheckConstraint("severity IN ('CRITICAL','HIGH','MEDIUM','LOW')", name="severity"),
        CheckConstraint(
            "status IN ('NEW','ACKNOWLEDGED','DISMISSED','RESOLVED')", name="status"
        ),
        {"schema": "ai"},
    )

    rule_code: Mapped[str] = mapped_column(String(50), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), nullable=False, default="MEDIUM")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("asset.assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="NEW", server_default="NEW", index=True
    )
    handled_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
