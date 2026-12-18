"""地址段服务：记录创建、容量计算与设备地址可分配性校验。"""

import ipaddress

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import IntersectionNetwork, IpPool, IpReservation, Subnet
from app.services.ipam.calculator import SubnetDetails
from app.services.ipam.errors import IpamInvalidRequest

_ASSIGNMENT_MESSAGES = {
    "OUT_OF_SUBNET": "IP {ip} 不属于地址段 {cidr}",
    "NETWORK_ADDRESS": "网络地址 {ip} 不可分配给设备",
    "BROADCAST_ADDRESS": "广播地址 {ip} 不可分配给设备",
    "GATEWAY_ADDRESS": "网关地址 {ip} 不可分配给普通设备",
    "RESERVED_ADDRESS": "保留地址 {ip} 不可分配给设备",
}


def next_sequence(db: Session, network_id, subnet_type: str) -> int:
    """下一个地址段序号：主段为 0，补充段从 1 递增。"""
    current = db.scalar(
        select(func.max(Subnet.subnet_sequence)).where(
            Subnet.network_id == network_id, Subnet.subnet_type == subnet_type
        )
    )
    if current is None:
        return 0 if subnet_type == "PRIMARY" else 1
    return int(current) + 1


def build_subnet_code(intersection_code: str, vlan_number: int, subnet_type: str, sequence: int) -> str:
    """生成可读且唯一的地址段编号，长度控制在 80 字符内。"""
    suffix = "PRIMARY" if subnet_type == "PRIMARY" else f"SUB-{sequence:02d}"
    tail = f"/VLAN{vlan_number}/{suffix}"
    keep = max(1, 80 - len(tail))
    return f"{intersection_code[:keep]}{tail}"


def create_subnet(
    db: Session,
    *,
    network: IntersectionNetwork,
    pool: IpPool,
    details: SubnetDetails,
    intersection_code: str,
    vlan_number: int,
    subnet_type: str,
    sequence: int,
    status: str,
    description: str | None = None,
    created_by: str | None = None,
) -> Subnet:
    """按计算结果写入地址段，并把网关登记为保留地址。"""
    subnet = Subnet(
        subnet_code=build_subnet_code(intersection_code, vlan_number, subnet_type, sequence),
        network_id=network.id,
        pool_id=pool.id,
        subnet_type=subnet_type,
        subnet_sequence=sequence,
        cidr=details.cidr,
        network_address=details.network_address,
        subnet_mask=details.subnet_mask,
        prefix_length=details.prefix_length,
        gateway_ip=details.gateway_ip,
        broadcast_address=details.broadcast_address,
        usable_start=details.usable_start,
        usable_end=details.usable_end,
        total_addresses=details.total_addresses,
        usable_count=details.usable_count,
        allocated_count=0,
        reserved_count=1,
        status=status,
        description=description,
        created_by=created_by,
    )
    db.add(subnet)
    db.flush()
    db.add(
        IpReservation(
            subnet_id=subnet.id,
            ip_address=details.gateway_ip,
            reason="网关地址",
            created_by=created_by,
        )
    )
    db.flush()
    return subnet


def create_primary_subnet(
    db: Session,
    *,
    network: IntersectionNetwork,
    pool: IpPool,
    details: SubnetDetails,
    intersection_code: str,
    vlan_number: int,
    created_by: str | None = None,
) -> Subnet:
    return create_subnet(
        db,
        network=network,
        pool=pool,
        details=details,
        intersection_code=intersection_code,
        vlan_number=vlan_number,
        subnet_type="PRIMARY",
        sequence=0,
        status="PLANNED",
        created_by=created_by,
    )


def create_supplement_subnet(
    db: Session,
    *,
    network: IntersectionNetwork,
    pool: IpPool,
    details: SubnetDetails,
    intersection_code: str,
    vlan_number: int,
    sequence: int,
    reason: str,
    created_by: str | None = None,
) -> Subnet:
    """新增补充地址段：独立成行、沿用原 VLAN、等待网络实施确认。"""
    return create_subnet(
        db,
        network=network,
        pool=pool,
        details=details,
        intersection_code=intersection_code,
        vlan_number=vlan_number,
        subnet_type="SUB",
        sequence=sequence,
        status="PENDING_NETWORK",
        description=reason,
        created_by=created_by,
    )


def remaining_capacity(subnet: Subnet) -> int:
    """当前地址段剩余可分配设备地址数（不含网关等保留地址）。"""
    return max(0, subnet.usable_count - subnet.reserved_count - subnet.allocated_count)


def network_subnets(db: Session, network_id) -> list[Subnet]:
    """路口网络下所有有效地址段（停用段不参与容量与冲突计算）。"""
    return list(
        db.scalars(
            select(Subnet)
            .where(Subnet.network_id == network_id, Subnet.status != "DISABLED")
            .order_by(Subnet.subnet_sequence)
        ).all()
    )


def validate_assignable(subnet: Subnet, ip: str, *, reserved_ips: set[str] | None = None) -> str:
    """校验 IP 能否分配给设备，返回规范化地址；不可分配时抛出 422。

    网络地址、广播地址、网关地址与保留地址都不属于普通设备可分配地址。
    """
    try:
        address = ipaddress.ip_address(ip)
    except ValueError as exc:
        raise IpamInvalidRequest(f"非法 IP 地址：{ip}", details={"reason": "INVALID_IP", "ip": ip}) from exc
    if address.version != 4:
        raise IpamInvalidRequest("仅支持 IPv4 设备地址", details={"reason": "INVALID_IP_FAMILY", "ip": ip})

    network = ipaddress.ip_network(str(subnet.cidr), strict=False)
    normalized = str(address)
    reason = None
    if address not in network:
        reason = "OUT_OF_SUBNET"
    elif address == network.network_address:
        reason = "NETWORK_ADDRESS"
    elif address == network.broadcast_address:
        reason = "BROADCAST_ADDRESS"
    elif normalized == str(ipaddress.ip_address(str(subnet.gateway_ip))):
        reason = "GATEWAY_ADDRESS"
    elif reserved_ips and normalized in reserved_ips:
        reason = "RESERVED_ADDRESS"

    if reason:
        raise IpamInvalidRequest(
            _ASSIGNMENT_MESSAGES[reason].format(ip=normalized, cidr=str(network)),
            details={"reason": reason, "ip": normalized, "subnet_id": str(subnet.id)},
        )
    return normalized
