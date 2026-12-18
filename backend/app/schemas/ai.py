"""智能辅助请求模型：建议处置。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

RecommendationStatus = Literal["ACKNOWLEDGED", "DISMISSED"]


class RecommendationStatusUpdate(BaseModel):
    """人工处置建议：确认或忽略。"""

    model_config = ConfigDict(extra="forbid")

    status: RecommendationStatus
