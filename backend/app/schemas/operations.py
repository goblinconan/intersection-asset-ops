"""运营接口请求模型：设备 IP 绑定、地址预留与系统参数维护。"""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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
