"""地址池扫描、网段对齐与碎片评估（纯函数，输入输出均为 CIDR 字符串）。

扫描逻辑：
- 只从所属地址池内部、按目标前缀自然对齐地取候选网段，天然不会越界；
- 跳过任意与已占用网段重叠的候选（数据库排他约束是最终防线，这里提前规避）；
- 池内无可用块时抛出容量不足错误，并给出碎片信息用于运维建议。
"""

import ipaddress
from bisect import bisect_left
from collections.abc import Iterable
from dataclasses import dataclass

from app.services.ipam.calculator import MAX_SUPPORTED_PREFIX
from app.services.ipam.errors import IpamInsufficientCapacity, IpamInvalidRequest


@dataclass(frozen=True)
class FreeSpace:
    """地址池使用情况与碎片评估。"""

    total_addresses: int
    used_addresses: int
    free_addresses: int
    utilization: float
    largest_free_cidr: str | None
    largest_free_addresses: int
    recommendation: str


def _parse_pool(pool_cidr: str) -> ipaddress.IPv4Network:
    try:
        pool = ipaddress.ip_network(pool_cidr, strict=True)
    except ValueError as exc:
        raise IpamInvalidRequest(
            f"非法地址池 CIDR：{pool_cidr}",
            details={"reason": "INVALID_POOL_CIDR", "pool_cidr": pool_cidr},
        ) from exc
    if pool.version != 4:
        raise IpamInvalidRequest("仅支持 IPv4 地址池", details={"pool_cidr": pool_cidr})
    return pool


def _occupied_intervals(cidrs: Iterable[str]) -> list[tuple[int, int]]:
    """把已占用网段转换为合并后的整数区间，便于二分判断重叠。"""
    intervals: list[tuple[int, int]] = []
    for cidr in cidrs:
        if not cidr:
            continue
        try:
            network = ipaddress.ip_network(str(cidr), strict=False)
        except ValueError as exc:
            raise IpamInvalidRequest(
                f"已占用网段非法：{cidr}",
                details={"reason": "INVALID_OCCUPIED_CIDR", "cidr": str(cidr)},
            ) from exc
        if network.version != 4:
            continue
        intervals.append((int(network.network_address), int(network.broadcast_address)))

    intervals.sort()
    merged: list[tuple[int, int]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _is_free(intervals: list[tuple[int, int]], start: int, end: int) -> bool:
    index = bisect_left(intervals, (start,))
    for position in (index - 1, index):
        if 0 <= position < len(intervals):
            occupied_start, occupied_end = intervals[position]
            if occupied_start <= end and start <= occupied_end:
                return False
    return True


def find_available_cidr(pool_cidr: str, prefix_length: int, occupied: Iterable[str] = ()) -> str:
    """在地址池中寻找第一个不与已占用网段重叠的候选地址段。"""
    pool = _parse_pool(pool_cidr)
    if (
        not isinstance(prefix_length, int)
        or isinstance(prefix_length, bool)
        or not pool.prefixlen <= prefix_length <= MAX_SUPPORTED_PREFIX
    ):
        raise IpamInvalidRequest(
            f"目标掩码 /{prefix_length} 不在地址池 {pool} 的可划分范围 "
            f"/{pool.prefixlen}~/{MAX_SUPPORTED_PREFIX} 内",
            details={
                "reason": "PREFIX_OUT_OF_POOL_RANGE",
                "pool_cidr": str(pool),
                "prefix_length": prefix_length,
            },
        )

    intervals = _occupied_intervals(occupied)
    for candidate in pool.subnets(new_prefix=prefix_length):
        if _is_free(intervals, int(candidate.network_address), int(candidate.broadcast_address)):
            return str(candidate)

    raise IpamInsufficientCapacity(
        f"地址池 {pool} 中已无连续的 /{prefix_length} 可用地址段",
        details={"pool_cidr": str(pool), "prefix_length": prefix_length},
    )


def free_space(pool_cidr: str, occupied: Iterable[str] = ()) -> FreeSpace:
    """统计地址池剩余容量，并给出最大连续块与碎片整理建议。"""
    pool = _parse_pool(pool_cidr)
    pool_start = int(pool.network_address)
    pool_end = int(pool.broadcast_address)
    total = pool.num_addresses

    intervals = _occupied_intervals(occupied)
    gaps: list[tuple[int, int]] = []
    used = 0
    cursor = pool_start
    for start, end in intervals:
        if end < pool_start or start > pool_end:
            continue
        start = max(start, pool_start)
        end = min(end, pool_end)
        if start > cursor:
            gaps.append((cursor, start - 1))
        cursor = max(cursor, end + 1)
        used += end - start + 1
    if cursor <= pool_end:
        gaps.append((cursor, pool_end))

    largest_cidr: str | None = None
    largest = 0
    for gap_start, gap_end in gaps:
        for block in ipaddress.summarize_address_range(
            ipaddress.IPv4Address(gap_start), ipaddress.IPv4Address(gap_end)
        ):
            if block.num_addresses > largest:
                largest = block.num_addresses
                largest_cidr = str(block)

    free = total - used
    utilization = round(used / total, 4)
    if free == 0:
        recommendation = "地址池已无可用地址，需扩容地址池或释放已占用网段"
    elif largest * 2 < free:
        recommendation = (
            f"地址池剩余 {free} 个地址，但最大连续块仅 {largest_cidr}（{largest} 个），"
            "碎片化明显，建议整理已占用网段或扩容地址池"
        )
    else:
        recommendation = f"地址池剩余 {free} 个地址，最大连续块 {largest_cidr}，余量充足"

    return FreeSpace(
        total_addresses=total,
        used_addresses=used,
        free_addresses=free,
        utilization=utilization,
        largest_free_cidr=largest_cidr,
        largest_free_addresses=largest,
        recommendation=recommendation,
    )
