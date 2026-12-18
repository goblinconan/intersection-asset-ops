"""巡检请求模型：计划、任务、开始、提交与取消。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

InspectionScopeType = Literal["GENERAL", "SITE", "ASSET"]
InspectionTaskStatus = Literal["PLANNED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]
InspectionItemResult = Literal["OK", "ABNORMAL", "SKIPPED"]
WorkOrderPriority = Literal["LOW", "MEDIUM", "HIGH", "URGENT"]


class ChecklistItem(BaseModel):
    """计划检查项定义：键在计划内唯一，现场按键回填结果。"""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    label: str = Field(min_length=1, max_length=200)
    required: bool = True


def _ensure_unique_keys(items: list[ChecklistItem]) -> list[ChecklistItem]:
    keys = [item.key for item in items]
    if len(keys) != len(set(keys)):
        raise ValueError("检查项键重复")
    return items


class InspectionPlanCreate(BaseModel):
    """新建巡检计划：缺省编码时由服务端生成。"""

    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, min_length=2, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    scope_type: InspectionScopeType = "GENERAL"
    site_id: UUID | None = None
    asset_id: UUID | None = None
    interval_days: int = Field(default=30, ge=1, le=365)
    checklist: list[ChecklistItem] = Field(min_length=1, max_length=50)
    enabled: bool = True

    @field_validator("checklist")
    @classmethod
    def check_unique(cls, value: list[ChecklistItem]) -> list[ChecklistItem]:
        return _ensure_unique_keys(value)


class InspectionPlanUpdate(BaseModel):
    """更新巡检计划：仅提交需要变更的字段。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    scope_type: InspectionScopeType | None = None
    site_id: UUID | None = None
    asset_id: UUID | None = None
    interval_days: int | None = Field(default=None, ge=1, le=365)
    checklist: list[ChecklistItem] | None = Field(default=None, min_length=1, max_length=50)
    enabled: bool | None = None

    @field_validator("checklist")
    @classmethod
    def check_unique(cls, value: list[ChecklistItem] | None) -> list[ChecklistItem] | None:
        if value is None:
            return None
        return _ensure_unique_keys(value)


class InspectionTaskCreate(BaseModel):
    """创建巡检任务：检查项从计划清单实例化。"""

    model_config = ConfigDict(extra="forbid")

    plan_id: UUID
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=1000)
    assignee: str | None = Field(default=None, max_length=100)
    due_at: datetime | None = None


class InspectionStart(BaseModel):
    """开始巡检：可同时认领处理人。"""

    model_config = ConfigDict(extra="forbid")

    assignee: str | None = Field(default=None, max_length=100)


class InspectionItemResultInput(BaseModel):
    """单个检查项结果：异常时建议填写备注。"""

    model_config = ConfigDict(extra="forbid")

    item_key: str = Field(min_length=1, max_length=50)
    result: InspectionItemResult
    remark: str | None = Field(default=None, max_length=500)


class InspectionComplete(BaseModel):
    """提交巡检：必填项全部判定后才允许提交。"""

    model_config = ConfigDict(extra="forbid")

    items: list[InspectionItemResultInput] = Field(min_length=1, max_length=50)
    summary: str | None = Field(default=None, max_length=1000)
    create_work_order: bool = False
    work_order_title: str | None = Field(default=None, min_length=1, max_length=300)
    priority: WorkOrderPriority = "HIGH"

    @field_validator("items")
    @classmethod
    def check_unique_items(cls, value: list[InspectionItemResultInput]) -> list[InspectionItemResultInput]:
        keys = [item.item_key for item in value]
        if len(keys) != len(set(keys)):
            raise ValueError("检查项结果重复提交")
        return value


class InspectionCancel(BaseModel):
    """取消巡检：记录取消原因，便于审计追溯。"""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)
