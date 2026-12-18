"""监控请求模型：监控源、资产映射、状态快照与告警。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["ZABBIX", "LIBRENMS", "SNMP", "MANUAL"]
SourceStatus = Literal["ACTIVE", "DISABLED"]
SnapshotState = Literal["ONLINE", "OFFLINE", "UNKNOWN"]
AlertSeverity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
AlertStatus = Literal["OPEN", "ACKNOWLEDGED", "RESOLVED", "CLOSED"]
WorkOrderType = Literal["FAULT", "MAINTENANCE", "SERVICE_REQUEST", "INSPECTION"]
WorkOrderPriority = Literal["LOW", "MEDIUM", "HIGH", "URGENT"]

CODE_FIELD = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")


class SourceCreate(BaseModel):
    """新建监控源。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    source_type: SourceType
    endpoint: str | None = Field(default=None, max_length=500)
    status: SourceStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class SourceUpdate(BaseModel):
    """更新监控源：编码与类型不可修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    endpoint: str | None = Field(default=None, max_length=500)
    status: SourceStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class MappingCreate(BaseModel):
    """新建资产映射：同一资产在同一监控源下只能出现一次。"""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    source_id: UUID
    external_id: str = Field(min_length=1, max_length=200)
    status: SourceStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class MappingUpdate(BaseModel):
    """更新映射：仅允许调整状态与说明。"""

    model_config = ConfigDict(extra="forbid")

    status: SourceStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class SnapshotCreate(BaseModel):
    """上报一次设备状态快照，采集时间缺省为服务器当前时间。"""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    source_id: UUID
    state: SnapshotState
    checked_at: datetime | None = None
    latency_ms: int | None = Field(default=None, ge=0, le=600000)
    message: str | None = Field(default=None, max_length=500)


class AlertUpsert(BaseModel):
    """告警上报：按（监控源, 外部告警号）幂等写入。"""

    model_config = ConfigDict(extra="forbid")

    source_id: UUID
    external_id: str = Field(min_length=1, max_length=200)
    asset_id: UUID | None = None
    title: str = Field(min_length=1, max_length=300)
    severity: AlertSeverity = "MEDIUM"
    occurred_at: datetime | None = None
    description: str | None = Field(default=None, max_length=1000)


class AlertResolve(BaseModel):
    """解决告警时可选填处理说明。"""

    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)


class AlertToWorkOrder(BaseModel):
    """告警转工单：缺省生成故障类工单，标题沿用告警标题。"""

    model_config = ConfigDict(extra="forbid")

    work_order_type: WorkOrderType = "FAULT"
    priority: WorkOrderPriority = "HIGH"
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=1000)
    assignee: str | None = Field(default=None, max_length=100)
    due_at: datetime | None = None
