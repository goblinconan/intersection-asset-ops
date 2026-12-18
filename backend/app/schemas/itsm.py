"""工单请求模型：新建、更新与状态流转。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

WorkOrderType = Literal["FAULT", "MAINTENANCE", "SERVICE_REQUEST", "INSPECTION"]
WorkOrderPriority = Literal["LOW", "MEDIUM", "HIGH", "URGENT"]
WorkOrderStatus = Literal[
    "OPEN", "ASSIGNED", "IN_PROGRESS", "PENDING_VERIFY", "CLOSED", "CANCELLED"
]


class WorkOrderCreate(BaseModel):
    """新建工单：编码缺省时由服务端生成。"""

    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, min_length=2, max_length=40)
    asset_id: UUID | None = None
    alert_id: UUID | None = None
    work_order_type: WorkOrderType = "FAULT"
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=1000)
    priority: WorkOrderPriority = "MEDIUM"
    assignee: str | None = Field(default=None, max_length=100)
    due_at: datetime | None = None


class WorkOrderUpdate(BaseModel):
    """更新工单基础信息：状态流转走 transitions 接口。"""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=1000)
    priority: WorkOrderPriority | None = None
    assignee: str | None = Field(default=None, max_length=100)
    due_at: datetime | None = None


class WorkOrderTransition(BaseModel):
    """工单状态流转：指派需有处理人，关闭需有处理结果。"""

    model_config = ConfigDict(extra="forbid")

    status: WorkOrderStatus
    assignee: str | None = Field(default=None, max_length=100)
    resolution: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=500)
