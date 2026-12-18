"""路口维护接口请求模型。"""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

IntersectionStatus = Literal["PLANNING", "ACTIVE", "SUSPENDED", "DISABLED"]


class IntersectionCreate(BaseModel):
    """新建路口：编码全局唯一，状态默认规划中。"""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$", description="路口编码")
    name: str = Field(min_length=2, max_length=200, description="路口名称")
    region_id: UUID | None = Field(default=None, description="所属行政区域")
    longitude: Decimal | None = Field(default=None, ge=-180, le=180, description="经度")
    latitude: Decimal | None = Field(default=None, ge=-90, le=90, description="纬度")
    status: IntersectionStatus = "PLANNING"
    description: str | None = Field(default=None, max_length=500)


class IntersectionUpdate(BaseModel):
    """更新路口基础信息：编码不可修改，未提交的字段保持不变。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    region_id: UUID | None = None
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    status: IntersectionStatus | None = None
    description: str | None = Field(default=None, max_length=500)


PoolStatus = Literal["ACTIVE", "RESERVED", "DISABLED"]


class PoolCreate(BaseModel):
    """新建地址池：CIDR 必须按前缀对齐，且在同一网络域内不与既有池重叠。"""

    model_config = ConfigDict(extra="forbid")

    network_domain_id: UUID
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=200)
    cidr: str = Field(min_length=9, max_length=18, description="如 10.10.0.0/16")
    status: PoolStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class PoolUpdate(BaseModel):
    """更新地址池：CIDR 与编码不可修改，避免破坏已划分地址段。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    status: PoolStatus | None = None
    description: str | None = Field(default=None, max_length=500)
