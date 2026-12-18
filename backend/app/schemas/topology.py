"""拓扑请求模型：设备接口与链路。"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

InterfaceStatus = Literal["UP", "DOWN", "DISABLED"]
LinkStatus = Literal["PLANNED", "UP", "DOWN", "DISABLED"]


class InterfaceCreate(BaseModel):
    """新建设备接口：名称在资产内唯一。"""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    name: str = Field(min_length=1, max_length=100)
    mac: str | None = Field(default=None, max_length=32)
    speed_mbps: int | None = Field(default=None, ge=10, le=800000)
    status: InterfaceStatus = "UP"
    description: str | None = Field(default=None, max_length=500)


class InterfaceUpdate(BaseModel):
    """更新设备接口。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    mac: str | None = Field(default=None, max_length=32)
    speed_mbps: int | None = Field(default=None, ge=10, le=800000)
    status: InterfaceStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class LinkCreate(BaseModel):
    """新建链路：两端接口不能相同。"""

    model_config = ConfigDict(extra="forbid")

    a_interface_id: UUID
    b_interface_id: UUID
    status: LinkStatus = "PLANNED"
    description: str | None = Field(default=None, max_length=500)


class LinkUpdate(BaseModel):
    """更新链路状态与说明。"""

    model_config = ConfigDict(extra="forbid")

    status: LinkStatus | None = None
    description: str | None = Field(default=None, max_length=500)
