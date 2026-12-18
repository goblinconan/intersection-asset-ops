"""Sub 补充地址段：容量判断、同 VLAN 新段生成与状态流转。"""

import uuid
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IntersectionNetwork, IpPool, Subnet, Vlan
from app.services.ipam.allocator import find_available_cidr
from app.services.ipam.calculator import SubnetDetails, build_subnet_details, calculate_prefix
from app.services.ipam.errors import IpamConflict
from app.services.ipam.params import get_gateway_strategy, get_growth_rate, get_prefix_range
from app.services.ipam.subnet import (
    build_subnet_code,
    create_supplement_subnet,
    network_subnets,
    next_sequence,
    remaining_capacity,
)

ACTIVATABLE_STATUSES = ("PLANNED", "PENDING_NETWORK")


@dataclass
class SupplementPlan:
    """Sub 扩容推演结果。"""

    network_id: uuid.UUID
    pool: IpPool
    intersection_code: str
    vlan_number: int
    sequence: int
    subnet_code: str
    details: SubnetDetails
    device_count: int
    remaining_capacity: int
    additional_devices: int
    growth_rate: float
    anchor_subnet_id: uuid.UUID

    def as_dict(self) -> dict:
        return {
            "network_id": str(self.network_id),
            "pool": {"id": str(self.pool.id), "code": self.pool.code, "cidr": str(self.pool.cidr)},
            "vlan": {"vlan_id": self.vlan_number, "inherited": True},
            "subnet": asdict(self.details),
            "subnet_code": self.subnet_code,
            "sequence": self.sequence,
            "planning": {
                "device_count": self.device_count,
                "remaining_capacity": self.remaining_capacity,
                "additional_devices": self.additional_devices,
                "growth_rate": self.growth_rate,
            },
            "anchor_subnet_id": str(self.anchor_subnet_id),
        }


def _vlan_number(db: Session, network: IntersectionNetwork) -> int:
    vlan = db.get(Vlan, network.vlan_id)
    if vlan is None:  # 边界：历史数据引用了已删除的 VLAN
        raise IpamConflict(
            "路口网络引用的 VLAN 不存在，无法沿用原 VLAN 扩容",
            details={"network_id": str(network.id), "vlan_ref": str(network.vlan_id)},
        )
    return vlan.vlan_id


def _occupied_cidrs(db: Session) -> list[str]:
    """全局已占用网段，保证新 Sub 不与任何现有地址段重叠。"""
    return [str(cidr) for cidr in db.scalars(select(Subnet.cidr).where(Subnet.status != "DISABLED"))]


def plan_supplement(
    db: Session,
    *,
    network: IntersectionNetwork,
    anchor: Subnet,
    intersection_code: str,
    device_count: int,
    growth_rate: float | None = None,
) -> SupplementPlan:
    """推演扩容方案：容量充足时不新建，容量不足时按新增需求独立计算掩码。"""
    subnets = network_subnets(db, network.id)
    remaining = sum(remaining_capacity(item) for item in subnets)
    if remaining >= device_count:
        raise IpamConflict(
            f"当前路口网络剩余可分配 {remaining} 个地址，"
            f"已满足 {device_count} 台设备需求，无需新增 Sub 地址段",
            details={"remaining_capacity": remaining, "requested": device_count},
        )

    rate = get_growth_rate(db, growth_rate)
    min_prefix, max_prefix = get_prefix_range(db)
    additional = device_count - remaining
    decision = calculate_prefix(additional, rate, 0, min_prefix=min_prefix, max_prefix=max_prefix)

    pool = db.get(IpPool, anchor.pool_id)
    if pool is None:  # 边界：地址池被删除前地址段仍存在（外键 RESTRICT 正常不会出现）
        raise IpamConflict("地址段所属地址池不存在", details={"pool_id": str(anchor.pool_id)})
    cidr = find_available_cidr(pool.cidr, decision.prefix_length, _occupied_cidrs(db))
    details = build_subnet_details(
        cidr,
        gateway_strategy=get_gateway_strategy(db),
        reserved_count=0,
    )

    vlan_number = _vlan_number(db, network)
    sequence = next_sequence(db, network.id, "SUB")
    return SupplementPlan(
        network_id=network.id,
        pool=pool,
        intersection_code=intersection_code,
        vlan_number=vlan_number,
        sequence=sequence,
        subnet_code=build_subnet_code(intersection_code, vlan_number, "SUB", sequence),
        details=details,
        device_count=device_count,
        remaining_capacity=remaining,
        additional_devices=additional,
        growth_rate=rate,
        anchor_subnet_id=anchor.id,
    )


def create_supplement(
    db: Session,
    *,
    network: IntersectionNetwork,
    plan: SupplementPlan,
    reason: str,
    created_by: str | None = None,
) -> Subnet:
    """落库补充地址段，状态为等待网络实施确认（PENDING_NETWORK）。"""
    return create_supplement_subnet(
        db,
        network=network,
        pool=plan.pool,
        details=plan.details,
        intersection_code=plan.intersection_code,
        vlan_number=plan.vlan_number,
        sequence=plan.sequence,
        reason=reason,
        created_by=created_by,
    )


def activate_subnet(db: Session, subnet: Subnet) -> IntersectionNetwork | None:
    """网络实施确认：PLANNED/PENDING_NETWORK 地址段转为 ACTIVE，路口网络同步启用。"""
    if subnet.status not in ACTIVATABLE_STATUSES:
        raise IpamConflict(
            f"地址段当前状态为 {subnet.status}，只有 {'/'.join(ACTIVATABLE_STATUSES)} 可确认实施完成",
            details={"subnet_id": str(subnet.id), "status": subnet.status},
        )
    subnet.status = "ACTIVE"
    network = db.get(IntersectionNetwork, subnet.network_id)
    if network is not None and network.status in ACTIVATABLE_STATUSES:
        network.status = "ACTIVE"
    db.flush()
    return network
