"""库存请求模型：仓库、备件与出入库。"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

WarehouseStatus = Literal["ACTIVE", "DISABLED"]
PartStatus = Literal["ACTIVE", "DISABLED"]

CODE_FIELD = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")


class WarehouseCreate(BaseModel):
    """新建备件仓库。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    site_id: UUID | None = None
    manager: str | None = Field(default=None, max_length=100)
    status: WarehouseStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class WarehouseUpdate(BaseModel):
    """更新仓库基础信息。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    site_id: UUID | None = None
    manager: str | None = Field(default=None, max_length=100)
    status: WarehouseStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class PartCreate(BaseModel):
    """新建备件目录项。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=1, max_length=50)
    specification: str | None = Field(default=None, max_length=200)
    unit: str = Field(default="个", min_length=1, max_length=20)
    min_stock: int = Field(default=0, ge=0, le=1000000)
    status: PartStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class PartUpdate(BaseModel):
    """更新备件目录项。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    specification: str | None = Field(default=None, max_length=200)
    unit: str | None = Field(default=None, min_length=1, max_length=20)
    min_stock: int | None = Field(default=None, ge=0, le=1000000)
    status: PartStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class StockMovementCreate(BaseModel):
    """入库或出库，数量必须大于 0。"""

    model_config = ConfigDict(extra="forbid")

    part_id: UUID
    warehouse_id: UUID
    quantity: int = Field(ge=1, le=1000000)
    work_order_id: UUID | None = None
    remark: str | None = Field(default=None, max_length=500)


class StockAdjustCreate(BaseModel):
    """盘点调整：quantity 为目标库存。"""

    model_config = ConfigDict(extra="forbid")

    part_id: UUID
    warehouse_id: UUID
    quantity: int = Field(ge=0, le=1000000)
    remark: str | None = Field(default=None, max_length=500)
