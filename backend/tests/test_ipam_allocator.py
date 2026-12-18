"""地址池扫描测试：对齐、避让已占用网段、池边界、碎片评估。"""

import pytest

from app.services.ipam.allocator import find_available_cidr, free_space
from app.services.ipam.errors import IpamInsufficientCapacity, IpamInvalidRequest


def test_first_candidate_starts_at_pool_network_address() -> None:
    assert find_available_cidr("10.10.0.0/24", 28) == "10.10.0.0/28"


def test_candidate_skips_occupied_block() -> None:
    assert find_available_cidr("10.10.0.0/24", 28, ["10.10.0.0/28"]) == "10.10.0.16/28"


def test_candidate_skips_occupied_supernet_block() -> None:
    # /27 占用块覆盖 10.10.0.0~10.10.0.31，下一个可用 /28 必须跳过整块
    assert find_available_cidr("10.10.0.0/24", 28, ["10.10.0.0/27"]) == "10.10.0.32/28"


def test_candidate_respects_prefix_alignment() -> None:
    # /23 池内按 /26 划分，结果必须落在 64 的整数倍上
    result = find_available_cidr("10.10.0.0/23", 26, ["10.10.0.0/26"])
    assert result == "10.10.0.64/26"


def test_exhausted_pool_raises_capacity_error() -> None:
    with pytest.raises(IpamInsufficientCapacity):
        find_available_cidr("10.10.0.0/28", 28, ["10.10.0.0/28"])


def test_prefix_smaller_than_pool_rejected() -> None:
    with pytest.raises(IpamInvalidRequest):
        find_available_cidr("10.10.0.0/24", 23)


def test_special_prefix_rejected() -> None:
    with pytest.raises(IpamInvalidRequest):
        find_available_cidr("10.10.0.0/24", 31)


def test_invalid_pool_cidr_rejected() -> None:
    with pytest.raises(IpamInvalidRequest):
        find_available_cidr("10.10.0.1/24", 28)


def test_free_space_on_empty_pool() -> None:
    usage = free_space("10.10.0.0/24")
    assert usage.total_addresses == 256
    assert usage.used_addresses == 0
    assert usage.free_addresses == 256
    assert usage.utilization == 0
    assert usage.largest_free_cidr == "10.10.0.0/24"
    assert "余量充足" in usage.recommendation


def test_free_space_half_used() -> None:
    usage = free_space("10.10.0.0/24", ["10.10.0.0/25"])
    assert usage.used_addresses == 128
    assert usage.free_addresses == 128
    assert usage.utilization == 0.5
    assert usage.largest_free_cidr == "10.10.0.128/25"


def test_free_space_reports_fragmentation() -> None:
    occupied = [f"10.0.0.{index}/28" for index in range(0, 256, 32)]
    usage = free_space("10.0.0.0/24", occupied)
    assert usage.free_addresses == 128
    assert usage.largest_free_addresses == 16
    assert "碎片化" in usage.recommendation


def test_free_space_ignores_outside_and_full_pool() -> None:
    usage = free_space("10.10.0.0/24", ["9.9.9.0/24", "10.10.0.0/24"])
    assert usage.free_addresses == 0
    assert usage.largest_free_cidr is None
    assert "扩容" in usage.recommendation
