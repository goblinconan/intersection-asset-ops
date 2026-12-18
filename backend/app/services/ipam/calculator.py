"""子网容量与掩码计算（纯函数，不访问数据库）。

计算规则来自设计方案 5.3：

    expected_devices = ceil(device_count * (1 + growth_rate))
    required_hosts   = expected_devices + 1（网关） + reserved_count
    prefix_length    = 32 - ceil(log2(required_hosts + 2))

结果必须落在允许的掩码区间内（默认 /24 ~ /30）。/31、/32 无法同时保留网关与
广播地址，明确拒绝；需求超出单地址段容量时抛出可读错误，而不是静默截断。
"""

import ipaddress
import math
from dataclasses import dataclass

from app.services.ipam.errors import IpamInsufficientCapacity, IpamInvalidRequest

MIN_PREFIX = 8
MAX_SUPPORTED_PREFIX = 30
GATEWAY_STRATEGIES = ("FIRST_USABLE", "LAST_USABLE")


@dataclass(frozen=True)
class PrefixDecision:
    """掩码选择结果，含容量核对所需数据。"""

    device_count: int
    growth_rate: float
    reserved_count: int
    expected_devices: int
    required_hosts: int
    prefix_length: int
    total_addresses: int
    usable_count: int
    device_capacity: int


@dataclass(frozen=True)
class SubnetDetails:
    """地址段派生字段：网络/掩码/网关/广播/可用范围与容量。"""

    cidr: str
    network_address: str
    subnet_mask: str
    prefix_length: int
    gateway_ip: str
    broadcast_address: str
    usable_start: str
    usable_end: str
    total_addresses: int
    usable_count: int
    device_capacity: int


def _validate_prefix_bounds(min_prefix: int, max_prefix: int) -> None:
    if not (MIN_PREFIX <= min_prefix <= max_prefix <= MAX_SUPPORTED_PREFIX):
        raise IpamInvalidRequest(
            f"掩码范围非法：/{min_prefix}~/{max_prefix}，"
            f"应满足 /{MIN_PREFIX} ≤ 起始 ≤ 结束 ≤ /{MAX_SUPPORTED_PREFIX}",
            details={"min_prefix": min_prefix, "max_prefix": max_prefix},
        )


def _prefix_capacity(prefix_length: int, reserved_count: int) -> tuple[int, int, int]:
    """返回 (总地址数, 可用主机数, 可分配设备数)。"""
    total = 2 ** (32 - prefix_length)
    usable = total - 2
    return total, usable, usable - 1 - reserved_count


def calculate_prefix(
    device_count: int,
    growth_rate: float = 0.2,
    reserved_count: int = 0,
    *,
    min_prefix: int = 24,
    max_prefix: int = 30,
) -> PrefixDecision:
    """按设备数量与扩容系数选择掩码，超出允许范围时明确报错。"""
    if not isinstance(device_count, int) or isinstance(device_count, bool) or device_count < 0:
        raise IpamInvalidRequest("设备数量必须为非负整数", details={"device_count": device_count})
    if not isinstance(growth_rate, int | float) or isinstance(growth_rate, bool) or not 0 <= growth_rate <= 1:
        raise IpamInvalidRequest("扩容系数必须在 0~1 之间", details={"growth_rate": growth_rate})
    if not isinstance(reserved_count, int) or isinstance(reserved_count, bool) or reserved_count < 0:
        raise IpamInvalidRequest("保留地址数量必须为非负整数", details={"reserved_count": reserved_count})
    _validate_prefix_bounds(min_prefix, max_prefix)

    expected_devices = math.ceil(device_count * (1 + growth_rate))
    required_hosts = expected_devices + 1 + reserved_count

    # 允许的最大子网由最小掩码（默认 /24）决定，超出则必须拆分规划
    _, _, max_devices = _prefix_capacity(min_prefix, reserved_count)
    if max_devices < 0:
        raise IpamInvalidRequest(
            f"保留地址数量 {reserved_count} 超过 /{min_prefix} 子网可保留上限",
            details={"reserved_count": reserved_count, "min_prefix": min_prefix},
        )
    if expected_devices > max_devices:
        raise IpamInsufficientCapacity(
            f"设备需求 {device_count} 台（含扩容后 {expected_devices} 台）"
            f"超过 /{min_prefix} 单地址段容量 {max_devices} 台，请拆分规划或调整掩码范围",
            details={
                "device_count": device_count,
                "expected_devices": expected_devices,
                "min_prefix": min_prefix,
                "max_device_capacity": max_devices,
            },
        )

    prefix_length = min(32 - math.ceil(math.log2(required_hosts + 2)), max_prefix)
    if prefix_length < min_prefix:
        _, _, min_devices = _prefix_capacity(min_prefix, reserved_count)
        raise IpamInsufficientCapacity(
            f"设备需求 {device_count} 台需要 /{prefix_length} 掩码，"
            f"小于允许的最小掩码 /{min_prefix}（最多容纳 {min_devices} 台设备），"
            "请拆分规划或调整掩码范围",
            details={
                "device_count": device_count,
                "expected_devices": expected_devices,
                "required_prefix": prefix_length,
                "min_prefix": min_prefix,
                "max_device_capacity": min_devices,
            },
        )

    total, usable, device_capacity = _prefix_capacity(prefix_length, reserved_count)
    return PrefixDecision(
        device_count=device_count,
        growth_rate=float(growth_rate),
        reserved_count=reserved_count,
        expected_devices=expected_devices,
        required_hosts=required_hosts,
        prefix_length=prefix_length,
        total_addresses=total,
        usable_count=usable,
        device_capacity=device_capacity,
    )


def build_subnet_details(
    cidr: str,
    *,
    gateway_strategy: str = "FIRST_USABLE",
    reserved_count: int = 0,
) -> SubnetDetails:
    """由 CIDR 推导网关、广播、可用范围与容量；CIDR 必须按前缀对齐。"""
    try:
        network = ipaddress.ip_network(cidr, strict=True)
    except ValueError as exc:
        raise IpamInvalidRequest(
            f"非法 CIDR：{cidr}（必须按前缀对齐，如 10.10.1.0/26）",
            details={"reason": "INVALID_CIDR", "cidr": cidr},
        ) from exc
    if network.version != 4:
        raise IpamInvalidRequest("仅支持 IPv4 地址段", details={"cidr": cidr, "version": network.version})
    if network.prefixlen > MAX_SUPPORTED_PREFIX:
        raise IpamInvalidRequest(
            f"不支持 /{network.prefixlen} 特殊掩码：/31、/32 无法保留网关与广播地址，请使用 /30 及更小掩码",
            details={"reason": "UNSUPPORTED_PREFIX", "cidr": cidr, "prefix_length": network.prefixlen},
        )
    if network.prefixlen < MIN_PREFIX:
        raise IpamInvalidRequest(
            f"掩码 /{network.prefixlen} 超出支持范围 /{MIN_PREFIX}~/{MAX_SUPPORTED_PREFIX}",
            details={"reason": "UNSUPPORTED_PREFIX", "cidr": cidr, "prefix_length": network.prefixlen},
        )

    strategy = (gateway_strategy or "FIRST_USABLE").upper()
    if strategy not in GATEWAY_STRATEGIES:
        raise IpamInvalidRequest(
            f"网关策略非法：{gateway_strategy}，仅支持 {'/'.join(GATEWAY_STRATEGIES)}",
            details={"gateway_strategy": gateway_strategy},
        )
    if not isinstance(reserved_count, int) or isinstance(reserved_count, bool) or reserved_count < 0:
        raise IpamInvalidRequest("保留地址数量必须为非负整数", details={"reserved_count": reserved_count})

    total_addresses = network.num_addresses
    usable_count = total_addresses - 2
    if reserved_count > usable_count - 1:
        raise IpamInvalidRequest(
            f"保留地址数量 {reserved_count} 超过子网 {cidr} 可分配上限 {usable_count - 1}",
            details={"cidr": cidr, "reserved_count": reserved_count, "usable_count": usable_count},
        )

    network_int = int(network.network_address)
    broadcast_int = int(network.broadcast_address)
    first_host = network_int + 1
    last_host = broadcast_int - 1
    if strategy == "FIRST_USABLE":
        gateway_int = first_host
        usable_start_int = first_host + 1
        usable_end_int = last_host
    else:
        gateway_int = last_host
        usable_start_int = first_host
        usable_end_int = last_host - 1

    return SubnetDetails(
        cidr=str(network),
        network_address=str(network.network_address),
        subnet_mask=str(network.netmask),
        prefix_length=network.prefixlen,
        gateway_ip=str(ipaddress.IPv4Address(gateway_int)),
        broadcast_address=str(network.broadcast_address),
        usable_start=str(ipaddress.IPv4Address(usable_start_int)),
        usable_end=str(ipaddress.IPv4Address(usable_end_int)),
        total_addresses=total_addresses,
        usable_count=usable_count,
        device_capacity=usable_count - 1 - reserved_count,
    )
