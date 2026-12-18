"""自动规划编排：预览与提交。

提交路径在同一数据库事务内对「地址池」和「网络域」分别加 PostgreSQL 事务级
advisory lock，把同一池/同一域的并发分配串行化，再重新扫描已占用网段与 VLAN，
避免并发请求拿到同一个 CIDR 或 VLAN；数据库排他约束作为最终防线。
"""

import uuid
from dataclasses import asdict, dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import Intersection, IntersectionNetwork, IpPool, NetworkDomain, Subnet
from app.services.ipam.allocator import FreeSpace, find_available_cidr, free_space
from app.services.ipam.audit import record as record_audit
from app.services.ipam.calculator import (
    PrefixDecision,
    SubnetDetails,
    build_subnet_details,
    calculate_prefix,
)
from app.services.ipam.errors import IpamConflict
from app.services.ipam.params import get_gateway_strategy, get_growth_rate, get_prefix_range
from app.services.ipam.subnet import create_primary_subnet
from app.services.ipam.vlan import allocate_vlan, preview_vlan

# 地址池使用率超过该阈值时在预览结果中提示扩容
POOL_USAGE_WARNING_THRESHOLD = 0.8


@dataclass
class PlanContext:
    """一次自动规划的全部推演结果，预览与提交共用。"""

    intersection: Intersection
    domain: NetworkDomain
    pool: IpPool
    device_count: int
    growth_rate: float
    vlan_mode: str
    decision: PrefixDecision
    usage: FreeSpace
    details: SubnetDetails
    vlan_number: int
    vlan_is_new: bool
    warnings: list[str]


def _lock(db: Session, key: str) -> None:
    """事务级 advisory lock，事务结束自动释放。"""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key)::bigint)"), {"key": key})


def _occupied_cidrs(db: Session) -> list[str]:
    """全局已占用网段：地址段 CIDR 排他约束是全局的，跨地址池也必须避让。"""
    return [str(cidr) for cidr in db.scalars(select(Subnet.cidr).where(Subnet.status != "DISABLED"))]


def _get_intersection(db: Session, intersection_id: uuid.UUID) -> Intersection:
    intersection = db.get(Intersection, intersection_id)
    if intersection is None:
        raise NotFoundError("路口不存在", details={"intersection_id": str(intersection_id)})
    return intersection


def _get_domain(db: Session, domain_id: uuid.UUID) -> NetworkDomain:
    domain = db.get(NetworkDomain, domain_id)
    if domain is None:
        raise NotFoundError("网络域不存在", details={"network_domain_id": str(domain_id)})
    if domain.status != "ACTIVE":
        raise IpamConflict(
            f"网络域 {domain.code} 当前状态为 {domain.status}，不可用于自动规划",
            details={"network_domain_id": str(domain.id), "status": domain.status},
        )
    return domain


def _get_pool(db: Session, pool_id: uuid.UUID, domain: NetworkDomain) -> IpPool:
    pool = db.get(IpPool, pool_id)
    if pool is None:
        raise NotFoundError("地址池不存在", details={"pool_id": str(pool_id)})
    if pool.network_domain_id != domain.id:
        raise IpamConflict(
            "地址池不属于指定网络域", details={"pool_id": str(pool.id), "network_domain_id": str(domain.id)}
        )
    if pool.status != "ACTIVE":
        raise IpamConflict(
            f"地址池 {pool.code} 当前状态为 {pool.status}，不可用于自动规划",
            details={"pool_id": str(pool.id), "status": pool.status},
        )
    return pool


def _ensure_new_network(db: Session, intersection_id: uuid.UUID, domain_id: uuid.UUID) -> None:
    existing = db.scalar(
        select(IntersectionNetwork.id).where(
            IntersectionNetwork.intersection_id == intersection_id,
            IntersectionNetwork.network_domain_id == domain_id,
        )
    )
    if existing is not None:
        raise IpamConflict(
            "该路口在指定网络域已存在网络并规划了主地址段；如需扩容请使用 Sub 补充地址段",
            details={"network_id": str(existing)},
        )


def _build_context(
    db: Session,
    *,
    intersection_id: uuid.UUID,
    network_domain_id: uuid.UUID,
    pool_id: uuid.UUID,
    device_count: int,
    growth_rate: float | None,
    reserved_count: int,
    vlan_mode: str,
    vlan_id: int | None,
) -> PlanContext:
    intersection = _get_intersection(db, intersection_id)
    domain = _get_domain(db, network_domain_id)
    pool = _get_pool(db, pool_id, domain)
    _ensure_new_network(db, intersection.id, domain.id)

    rate = get_growth_rate(db, growth_rate)
    min_prefix, max_prefix = get_prefix_range(db)
    decision = calculate_prefix(
        device_count,
        rate,
        reserved_count,
        min_prefix=min_prefix,
        max_prefix=max_prefix,
    )

    occupied = _occupied_cidrs(db)
    usage = free_space(pool.cidr, occupied)
    cidr = find_available_cidr(pool.cidr, decision.prefix_length, occupied)
    details = build_subnet_details(
        cidr,
        gateway_strategy=get_gateway_strategy(db),
        reserved_count=reserved_count,
    )
    vlan_number, vlan_is_new = preview_vlan(db, domain.id, mode=vlan_mode, vlan_id=vlan_id)

    warnings: list[str] = []
    if usage.utilization >= POOL_USAGE_WARNING_THRESHOLD:
        warnings.append(f"地址池使用率已达 {usage.utilization:.0%}，建议尽快扩容地址池")
    spare = details.device_capacity - decision.expected_devices
    if spare <= 2:
        warnings.append(
            f"地址段 {details.cidr} 在满足扩容后需求后仅余 {max(spare, 0)} 个设备地址，后续扩容将需要新增 Sub"
        )

    return PlanContext(
        intersection=intersection,
        domain=domain,
        pool=pool,
        device_count=device_count,
        growth_rate=rate,
        vlan_mode=(vlan_mode or "AUTO").upper(),
        decision=decision,
        usage=usage,
        details=details,
        vlan_number=vlan_number,
        vlan_is_new=vlan_is_new,
        warnings=warnings,
    )


def _payload(context: PlanContext) -> dict:
    return {
        "intersection": {
            "id": str(context.intersection.id),
            "code": context.intersection.code,
            "name": context.intersection.name,
        },
        "network_domain": {
            "id": str(context.domain.id),
            "code": context.domain.code,
            "name": context.domain.name,
        },
        "pool": {"id": str(context.pool.id), "code": context.pool.code, "cidr": str(context.pool.cidr)},
        "vlan": {
            "mode": context.vlan_mode,
            "vlan_id": context.vlan_number,
            "is_new": context.vlan_is_new,
        },
        "planning": {
            "device_count": context.device_count,
            "growth_rate": context.growth_rate,
            "expected_devices": context.decision.expected_devices,
            "reserved_count": context.decision.reserved_count,
            "prefix_length": context.decision.prefix_length,
            "device_capacity": context.details.device_capacity,
        },
        "subnet": asdict(context.details),
        "pool_usage": asdict(context.usage),
        "warnings": context.warnings,
    }


def preview_plan(
    db: Session,
    *,
    intersection_id: uuid.UUID,
    network_domain_id: uuid.UUID,
    pool_id: uuid.UUID,
    device_count: int,
    growth_rate: float | None = None,
    reserved_count: int = 0,
    vlan_mode: str = "AUTO",
    vlan_id: int | None = None,
) -> dict:
    """只读推演自动规划结果，不写数据库。"""
    context = _build_context(
        db,
        intersection_id=intersection_id,
        network_domain_id=network_domain_id,
        pool_id=pool_id,
        device_count=device_count,
        growth_rate=growth_rate,
        reserved_count=reserved_count,
        vlan_mode=vlan_mode,
        vlan_id=vlan_id,
    )
    return _payload(context)


def commit_plan(
    db: Session,
    *,
    intersection_id: uuid.UUID,
    network_domain_id: uuid.UUID,
    pool_id: uuid.UUID,
    device_count: int,
    growth_rate: float | None = None,
    reserved_count: int = 0,
    vlan_mode: str = "AUTO",
    vlan_id: int | None = None,
    operator: str | None = None,
) -> dict:
    """确认自动规划：创建路口网络、VLAN、主地址段与网关保留地址。"""
    pool = db.get(IpPool, pool_id)
    if pool is None:
        raise NotFoundError("地址池不存在", details={"pool_id": str(pool_id)})
    _lock(db, f"ipam:pool:{pool.id}")
    _lock(db, f"ipam:vlan:{network_domain_id}")

    context = _build_context(
        db,
        intersection_id=intersection_id,
        network_domain_id=network_domain_id,
        pool_id=pool_id,
        device_count=device_count,
        growth_rate=growth_rate,
        reserved_count=reserved_count,
        vlan_mode=vlan_mode,
        vlan_id=vlan_id,
    )
    vlan, vlan_created = allocate_vlan(db, context.domain.id, mode=vlan_mode, vlan_id=vlan_id)
    network = IntersectionNetwork(
        intersection_id=context.intersection.id,
        network_domain_id=context.domain.id,
        vlan_id=vlan.id,
        status="PLANNED",
    )
    db.add(network)
    db.flush()

    subnet = create_primary_subnet(
        db,
        network=network,
        pool=context.pool,
        details=context.details,
        intersection_code=context.intersection.code,
        vlan_number=vlan.vlan_id,
        created_by=operator,
    )
    record_audit(
        db,
        operator=operator,
        operation_type="CREATE",
        business_type="subnet",
        business_id=str(subnet.id),
        new_value={
            "intersection_code": context.intersection.code,
            "network_domain_code": context.domain.code,
            "pool_code": context.pool.code,
            "vlan_id": vlan.vlan_id,
            "cidr": context.details.cidr,
            "gateway_ip": context.details.gateway_ip,
            "prefix_length": context.details.prefix_length,
            "device_count": context.device_count,
            "growth_rate": context.growth_rate,
        },
        reason="自动规划创建主地址段",
    )

    payload = _payload(context)
    payload["vlan"] = {
        "mode": context.vlan_mode,
        "vlan_id": vlan.vlan_id,
        "is_new": vlan_created,
    }
    payload["created"] = {
        "network_id": str(network.id),
        "vlan_id": str(vlan.id),
        "vlan_number": vlan.vlan_id,
        "subnet_id": str(subnet.id),
        "subnet_code": subnet.subnet_code,
    }
    return payload
