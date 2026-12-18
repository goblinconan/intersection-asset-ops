"""数据库测试的对象构造辅助，避免每个用例重复写必填字段。"""

import ipaddress

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Device,
    DeviceType,
    Intersection,
    IntersectionNetwork,
    IpPool,
    NetworkDomain,
    Subnet,
    Vlan,
)


def make_domain(db: Session, code: str = "DOM-A", name: str = "专网 A") -> NetworkDomain:
    domain = NetworkDomain(code=code, name=name)
    db.add(domain)
    db.flush()
    return domain


def make_pool(
    db: Session,
    domain: NetworkDomain,
    cidr: str = "10.10.0.0/16",
    code: str = "POOL-A",
    status: str = "ACTIVE",
) -> IpPool:
    network = ipaddress.ip_network(cidr)
    pool = IpPool(
        network_domain_id=domain.id,
        code=code,
        name=f"{code} 地址池",
        cidr=str(network),
        prefix_length=network.prefixlen,
        status=status,
    )
    db.add(pool)
    db.flush()
    return pool


def make_intersection(db: Session, code: str = "TJ-0001", name: str = "A 路口") -> Intersection:
    intersection = Intersection(code=code, name=name)
    db.add(intersection)
    db.flush()
    return intersection


def make_network(
    db: Session,
    intersection: Intersection,
    domain: NetworkDomain,
    vlan_id: int = 120,
) -> IntersectionNetwork:
    vlan = Vlan(network_domain_id=domain.id, vlan_id=vlan_id, vlan_name=f"VLAN{vlan_id}", status="IN_USE")
    db.add(vlan)
    db.flush()
    network = IntersectionNetwork(
        intersection_id=intersection.id,
        network_domain_id=domain.id,
        vlan_id=vlan.id,
    )
    db.add(network)
    db.flush()
    return network


def make_subnet(
    db: Session,
    network: IntersectionNetwork,
    pool: IpPool,
    cidr: str = "10.10.1.0/28",
    subnet_type: str = "PRIMARY",
    sequence: int = 0,
    status: str = "PLANNED",
) -> Subnet:
    net = ipaddress.ip_network(cidr)
    hosts = list(net.hosts())
    subnet = Subnet(
        network_id=network.id,
        pool_id=pool.id,
        subnet_type=subnet_type,
        subnet_sequence=sequence,
        cidr=str(net),
        network_address=str(net.network_address),
        subnet_mask=str(net.netmask),
        prefix_length=net.prefixlen,
        gateway_ip=str(hosts[0]),
        broadcast_address=str(net.broadcast_address),
        usable_start=str(hosts[1]),
        usable_end=str(hosts[-1]),
        total_addresses=net.num_addresses,
        usable_count=len(hosts),
        status=status,
    )
    db.add(subnet)
    db.flush()
    return subnet


def make_device_type(db: Session, code: str = "SIGNAL") -> DeviceType:
    # 开发库可能已执行 seed，存在同编码字典项时直接复用，保证用例可重复执行
    existing = db.scalar(select(DeviceType).where(DeviceType.code == code))
    if existing is not None:
        return existing
    device_type = DeviceType(code=code, name="信号机")
    db.add(device_type)
    db.flush()
    return device_type


def make_device(
    db: Session,
    intersection: Intersection,
    device_type: DeviceType,
    code: str = "DEV-001",
) -> Device:
    device = Device(
        intersection_id=intersection.id,
        device_type_id=device_type.id,
        device_code=code,
        device_name=f"{code} 设备",
    )
    db.add(device)
    db.flush()
    return device
