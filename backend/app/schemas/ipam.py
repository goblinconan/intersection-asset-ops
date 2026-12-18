"""IPAM 接口请求模型。"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError


class PlanRequest(BaseModel):
    """自动规划请求：支持总量或按设备类型明细两种输入方式。"""

    model_config = ConfigDict(extra="forbid")

    intersection_id: UUID
    network_domain_id: UUID
    pool_id: UUID
    device_count: int | None = Field(default=None, ge=0, description="设备总数（与 device_counts 二选一）")
    device_counts: dict[str, int] | None = Field(
        default=None, description="按设备类型编码统计的设备数量，如 {'SIGNAL': 2, 'CCTV': 15}"
    )
    growth_rate: float | None = Field(default=None, ge=0, le=1, description="扩容系数，缺省读取系统参数")
    reserved_count: int = Field(default=0, ge=0, le=30, description="网关之外的额外保留地址数")
    vlan_mode: Literal["AUTO", "EXPLICIT"] = "AUTO"
    vlan_id: int | None = Field(default=None, ge=1, le=4094, description="vlan_mode=EXPLICIT 时必填")
    created_by: str | None = Field(default=None, max_length=100)

    @property
    def total_devices(self) -> int:
        if self.device_counts:
            return sum(self.device_counts.values())
        return self.device_count or 0

    @model_validator(mode="after")
    def _check_inputs(self) -> "PlanRequest":
        if self.device_counts:
            for code, count in self.device_counts.items():
                if not code.strip():
                    raise PydanticCustomError("empty_device_code", "设备类型编码不能为空")
                if count < 0:
                    raise PydanticCustomError(
                        "negative_device_count",
                        "设备类型 {code} 的数量不能为负数",
                        {"code": code},
                    )
        if self.device_count is None and not self.device_counts:
            raise PydanticCustomError(
                "device_requirement_missing", "device_count 与 device_counts 至少提供一项"
            )
        if self.device_count is not None and self.device_counts:
            total = sum(self.device_counts.values())
            if self.device_count != total:
                raise PydanticCustomError(
                    "device_count_mismatch",
                    "device_count={declared} 与 device_counts 合计 {total} 不一致",
                    {"declared": self.device_count, "total": total},
                )
        if self.vlan_mode == "EXPLICIT" and self.vlan_id is None:
            raise PydanticCustomError("vlan_id_required", "vlan_mode=EXPLICIT 时必须提供 vlan_id")
        return self

    def as_service_kwargs(self) -> dict:
        return {
            "intersection_id": self.intersection_id,
            "network_domain_id": self.network_domain_id,
            "pool_id": self.pool_id,
            "device_count": self.total_devices,
            "growth_rate": self.growth_rate,
            "reserved_count": self.reserved_count,
            "vlan_mode": self.vlan_mode,
            "vlan_id": self.vlan_id,
        }


class SupplementRequest(BaseModel):
    """Sub 扩容请求。"""

    model_config = ConfigDict(extra="forbid")

    device_count: int = Field(ge=1, le=10000, description="本次需要新增承载的设备数量")
    growth_rate: float | None = Field(default=None, ge=0, le=1)
    reason: str = Field(min_length=2, max_length=500, description="扩容原因，写入地址段说明与审计日志")
    created_by: str | None = Field(default=None, max_length=100)


class ActivationRequest(BaseModel):
    """网络实施确认请求。"""

    model_config = ConfigDict(extra="forbid")

    operator: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500, description="实施说明，写入审计日志")
