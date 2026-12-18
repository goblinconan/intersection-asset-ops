"""资产主数据请求模型：组织、区域、路口、机房、机柜、分类、型号、资产台账。"""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

OrgType = Literal["GOV", "COMPANY", "DEPARTMENT"]
EnabledStatus = Literal["ACTIVE", "DISABLED"]
SiteStatus = Literal["PLANNING", "ACTIVE", "SUSPENDED", "DISABLED"]
AssetStatus = Literal[
    "DRAFT",
    "REGISTERED",
    "IN_STOCK",
    "ASSIGNED",
    "INSTALLING",
    "ACTIVE",
    "MAINTENANCE",
    "RETIRED",
    "DISPOSED",
]

CODE_FIELD = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")


class OrgOrganizationCreate(BaseModel):
    """新建组织：编码全局唯一。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    parent_id: UUID | None = None
    org_type: OrgType = "GOV"
    status: EnabledStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class OrgOrganizationUpdate(BaseModel):
    """更新组织：编码不可修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    parent_id: UUID | None = None
    org_type: OrgType | None = None
    status: EnabledStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class OrgRegionCreate(BaseModel):
    """新建区域：level 1–5，可挂靠组织与父区域。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    parent_id: UUID | None = None
    level: int = Field(default=3, ge=1, le=5)
    organization_id: UUID | None = None
    status: EnabledStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class OrgRegionUpdate(BaseModel):
    """更新区域：编码不可修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    parent_id: UUID | None = None
    level: int | None = Field(default=None, ge=1, le=5)
    organization_id: UUID | None = None
    status: EnabledStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class SiteCreate(BaseModel):
    """新建路口/场地：编码全局唯一。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    region_id: UUID | None = None
    organization_id: UUID | None = None
    address: str | None = Field(default=None, max_length=300)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    status: SiteStatus = "PLANNING"
    description: str | None = Field(default=None, max_length=500)


class SiteUpdate(BaseModel):
    """更新路口/场地：编码不可修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    region_id: UUID | None = None
    organization_id: UUID | None = None
    address: str | None = Field(default=None, max_length=300)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    status: SiteStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class RoomCreate(BaseModel):
    """新建机房：同一路口内机房编码唯一。"""

    model_config = ConfigDict(extra="forbid")

    room_code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str | None = Field(default=None, max_length=200)
    floor: str | None = Field(default=None, max_length=30)
    status: EnabledStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class RoomUpdate(BaseModel):
    """更新机房。"""

    model_config = ConfigDict(extra="forbid")

    room_code: str | None = Field(default=None, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str | None = Field(default=None, max_length=200)
    floor: str | None = Field(default=None, max_length=30)
    status: EnabledStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class RackCreate(BaseModel):
    """新建机柜：同一机房内机柜编码唯一。"""

    model_config = ConfigDict(extra="forbid")

    rack_code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str | None = Field(default=None, max_length=200)
    u_height: int = Field(default=42, ge=1, le=60)
    status: EnabledStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class RackUpdate(BaseModel):
    """更新机柜。"""

    model_config = ConfigDict(extra="forbid")

    rack_code: str | None = Field(default=None, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str | None = Field(default=None, max_length=200)
    u_height: int | None = Field(default=None, ge=1, le=60)
    status: EnabledStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class AssetCategoryCreate(BaseModel):
    """新建设备分类：支持父子层级。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=100)
    parent_id: UUID | None = None
    description: str | None = Field(default=None, max_length=500)


class AssetCategoryUpdate(BaseModel):
    """更新设备分类：编码不可修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=100)
    parent_id: UUID | None = None
    description: str | None = Field(default=None, max_length=500)


class DeviceModelCreate(BaseModel):
    """新建设备型号：厂商 + 型号唯一。"""

    model_config = ConfigDict(extra="forbid")

    vendor: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=100)
    category_id: UUID | None = None
    description: str | None = Field(default=None, max_length=500)


class DeviceModelUpdate(BaseModel):
    """更新设备型号。"""

    model_config = ConfigDict(extra="forbid")

    vendor: str | None = Field(default=None, min_length=1, max_length=100)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    category_id: UUID | None = None
    description: str | None = Field(default=None, max_length=500)


class AssetCreate(BaseModel):
    """新建资产：资产编号全局唯一，初始状态 DRAFT。"""

    model_config = ConfigDict(extra="forbid")

    asset_no: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=200)
    serial_no: str | None = Field(default=None, max_length=100)
    category_id: UUID | None = None
    model_id: UUID | None = None
    site_id: UUID | None = None
    room_id: UUID | None = None
    rack_id: UUID | None = None
    organization_id: UUID | None = None
    purchased_at: date | None = None
    warranty_end: date | None = None
    description: str | None = Field(default=None, max_length=500)


class AssetUpdate(BaseModel):
    """更新资产基础信息：资产编号与状态不可直接修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    serial_no: str | None = Field(default=None, max_length=100)
    category_id: UUID | None = None
    model_id: UUID | None = None
    site_id: UUID | None = None
    room_id: UUID | None = None
    rack_id: UUID | None = None
    organization_id: UUID | None = None
    purchased_at: date | None = None
    warranty_end: date | None = None
    description: str | None = Field(default=None, max_length=500)


class AssetTransition(BaseModel):
    """资产状态迁移：必须给出原因，按状态机校验。"""

    model_config = ConfigDict(extra="forbid")

    to_status: AssetStatus
    reason: str = Field(min_length=2, max_length=500)


class AssetAssign(BaseModel):
    """资产领用：指定组织与责任人。"""

    model_config = ConfigDict(extra="forbid")

    org_id: UUID | None = None
    custodian: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class AssetReturn(BaseModel):
    """资产归还：结束当前有效领用记录。"""

    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)
