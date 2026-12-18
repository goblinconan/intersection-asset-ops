"""运营接口请求模型：设备 IP 绑定、地址预留、变更审批与系统参数维护。"""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ChangeRequestType = Literal["IP_CHANGE", "SUB_EXPANSION", "VLAN_ADJUST", "DEVICE_OFFLINE"]


class DeviceIpBindRequest(BaseModel):
    """设备 IP 绑定请求；设备已有生效绑定时按换址处理。"""

    model_config = ConfigDict(extra="forbid")

    subnet_id: UUID = Field(description="地址段 ID，必须属于设备所在路口")
    ip_address: str = Field(min_length=7, max_length=45, description="待绑定的 IPv4 地址")
    reason: str = Field(min_length=2, max_length=500, description="绑定或换址原因，写入审计日志")


class DeviceIpReleaseRequest(BaseModel):
    """设备 IP 释放请求。"""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=2, max_length=500, description="释放原因，写入审计日志")


class ReservationCreateRequest(BaseModel):
    """保留地址创建请求。"""

    model_config = ConfigDict(extra="forbid")

    ip_address: str = Field(min_length=7, max_length=45, description="需保留的 IPv4 地址")
    reason: str = Field(min_length=2, max_length=500, description="保留原因，如互联地址、管理地址")


class ReservationReleaseRequest(BaseModel):
    """保留地址释放请求。"""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=2, max_length=500, description="释放原因，写入审计日志")


class SystemConfigUpdateRequest(BaseModel):
    """系统参数更新请求，值的类型需与参数定义一致。"""

    model_config = ConfigDict(extra="forbid")

    value: Any = Field(description="新的参数值，按 value_type 校验")


class ChangeRequestCreateRequest(BaseModel):
    """变更申请草稿：目标对象与前后值按变更类型约定填写。"""

    model_config = ConfigDict(extra="forbid")

    request_type: ChangeRequestType = Field(description="变更类型")
    target_type: str = Field(min_length=1, max_length=50, description="目标对象类型，如 DEVICE/SUBNET")
    target_id: str = Field(min_length=1, max_length=100, description="目标对象 ID 或业务编号")
    before_value: dict[str, Any] | None = Field(default=None, description="变更前值快照，用于详情对照")
    after_value: dict[str, Any] | None = Field(default=None, description="变更后值，实施时据此执行")
    reason: str = Field(min_length=2, max_length=1000, description="变更原因，写入审计日志")


class ChangeRequestUpdateRequest(BaseModel):
    """草稿编辑：仅允许调整目标对象、前后值与原因。"""

    model_config = ConfigDict(extra="forbid")

    target_type: str | None = Field(default=None, min_length=1, max_length=50)
    target_id: str | None = Field(default=None, min_length=1, max_length=100)
    before_value: dict[str, Any] | None = None
    after_value: dict[str, Any] | None = None
    reason: str | None = Field(default=None, min_length=2, max_length=1000)


class ChangeRequestReviewRequest(BaseModel):
    """审批通过：审批意见可选。"""

    model_config = ConfigDict(extra="forbid")

    comment: str | None = Field(default=None, max_length=1000, description="审批意见")


class ChangeRequestRejectRequest(BaseModel):
    """审批驳回：必须填写驳回原因。"""

    model_config = ConfigDict(extra="forbid")

    comment: str = Field(min_length=2, max_length=1000, description="驳回原因")


class ChangeRequestCancelRequest(BaseModel):
    """申请人撤销变更单。"""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=2, max_length=500, description="撤销原因，写入审计日志")


class ChangeRequestImplementRequest(BaseModel):
    """实施完成回填：VLAN 调整与设备下线必须填写实施说明。"""

    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=1000, description="实施说明，记录执行结果")
