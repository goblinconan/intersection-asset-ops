"""网络资源请求模型：网络域、地址池、VLAN、网段、IP 地址与绑定。"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, IPvAnyAddress, IPvAnyNetwork

PoolStatus = Literal["ACTIVE", "RESERVED", "DISABLED"]
VlanStatus = Literal["AVAILABLE", "IN_USE", "RESERVED", "DISABLED"]
PrefixRole = Literal["PRIMARY", "SUB"]
PrefixStatus = Literal["PLANNED", "PENDING_NETWORK", "ACTIVE", "DISABLED"]
AddressStatus = Literal["AVAILABLE", "RESERVED", "ASSIGNED", "RELEASED"]

CODE_FIELD = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")


class DomainCreate(BaseModel):
    """新建网络域。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    status: Literal["ACTIVE", "DISABLED"] = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class DomainUpdate(BaseModel):
    """更新网络域。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    status: Literal["ACTIVE", "DISABLED"] | None = None
    description: str | None = Field(default=None, max_length=500)


class PoolCreate(BaseModel):
    """新建地址池：CIDR 决定掩码长度。"""

    model_config = ConfigDict(extra="forbid")

    network_domain_id: UUID
    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    cidr: IPvAnyNetwork
    status: PoolStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class PoolUpdate(BaseModel):
    """更新地址池：CIDR 不可修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    status: PoolStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class VlanCreate(BaseModel):
    """新建 VLAN：同一网络域内 VLAN ID 唯一。"""

    model_config = ConfigDict(extra="forbid")

    network_domain_id: UUID
    vlan_id: int = Field(ge=1, le=4094)
    name: str = Field(default="", max_length=200)
    status: VlanStatus = "AVAILABLE"
    locked: bool = False
    description: str | None = Field(default=None, max_length=500)


class VlanUpdate(BaseModel):
    """更新 VLAN：所属网络域与 VLAN ID 不可修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=200)
    status: VlanStatus | None = None
    locked: bool | None = None
    description: str | None = Field(default=None, max_length=500)


class PrefixCreate(BaseModel):
    """新建网段：网段之间默认不得重叠。"""

    model_config = ConfigDict(extra="forbid")

    pool_id: UUID
    prefix: IPvAnyNetwork
    vlan_id: UUID | None = None
    site_id: UUID | None = None
    parent_id: UUID | None = None
    code: str | None = Field(default=None, max_length=80)
    role: PrefixRole = "PRIMARY"
    sequence: int = Field(default=0, ge=0)
    gateway: IPvAnyAddress | None = None
    status: PrefixStatus = "PLANNED"
    description: str | None = Field(default=None, max_length=500)


class PrefixUpdate(BaseModel):
    """更新网段：网段地址不可修改。"""

    model_config = ConfigDict(extra="forbid")

    vlan_id: UUID | None = None
    site_id: UUID | None = None
    parent_id: UUID | None = None
    code: str | None = Field(default=None, max_length=80)
    gateway: IPvAnyAddress | None = None
    status: PrefixStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class AddressCreate(BaseModel):
    """新建 IP 记录：地址必须落在所属网段内。"""

    model_config = ConfigDict(extra="forbid")

    prefix_id: UUID
    address: IPvAnyAddress
    status: AddressStatus = "AVAILABLE"
    description: str | None = Field(default=None, max_length=500)


class AddressUpdate(BaseModel):
    """更新 IP 记录状态与说明。"""

    model_config = ConfigDict(extra="forbid")

    status: AddressStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class AddressBind(BaseModel):
    """IP 绑定到资产与接口。"""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    interface_id: UUID | None = None
    note: str | None = Field(default=None, max_length=500)


class AddressRelease(BaseModel):
    """解除 IP 绑定。"""

    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)
