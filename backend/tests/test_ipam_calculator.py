"""子网计算测试：与标准 IPv4 容量结果对齐，并覆盖边界与错误输入。"""

import ipaddress

import pytest

from app.services.ipam.calculator import (
    build_subnet_details,
    calculate_prefix,
)
from app.services.ipam.errors import IpamInsufficientCapacity, IpamInvalidRequest


@pytest.mark.parametrize("prefix", [24, 25, 26, 27, 28, 29, 30])
def test_subnet_details_match_standard_capacity(prefix: int) -> None:
    cidr = f"10.20.30.0/{prefix}"
    network = ipaddress.ip_network(cidr)
    details = build_subnet_details(cidr)

    assert details.cidr == str(network)
    assert details.network_address == str(network.network_address)
    assert details.subnet_mask == str(network.netmask)
    assert details.broadcast_address == str(network.broadcast_address)
    assert details.total_addresses == network.num_addresses
    assert details.usable_count == network.num_addresses - 2
    assert details.prefix_length == prefix
    assert details.gateway_ip == str(network.network_address + 1)
    assert details.usable_start == str(network.network_address + 2)
    assert details.usable_end == str(network.broadcast_address - 1)
    # 网关不属于普通设备可分配地址
    assert details.device_capacity == details.usable_count - 1


def test_prefix_decision_is_minimal_but_sufficient() -> None:
    for device_count in (0, 1, 2, 5, 12, 20, 40, 60, 100):
        decision = calculate_prefix(device_count, growth_rate=0.2)
        assert decision.device_capacity >= decision.expected_devices
        assert decision.total_addresses == 2 ** (32 - decision.prefix_length)
        assert decision.usable_count == decision.total_addresses - 2
        if decision.prefix_length < 30:
            smaller = build_subnet_details(f"10.0.0.0/{decision.prefix_length + 1}")
            assert smaller.device_capacity < decision.expected_devices


def test_design_examples_with_and_without_growth() -> None:
    # 60 台设备按设计公式无扩容时为 /26；加 20% 扩容后升为 /25
    assert calculate_prefix(60, growth_rate=0).prefix_length == 26
    assert calculate_prefix(60, growth_rate=0.2).prefix_length == 25
    assert calculate_prefix(60, growth_rate=0.2).expected_devices == 72
    assert calculate_prefix(5, growth_rate=0.2).prefix_length == 28
    assert calculate_prefix(0, growth_rate=0.2).prefix_length == 30


def test_excessive_demand_rejected() -> None:
    with pytest.raises(IpamInsufficientCapacity):
        calculate_prefix(300, growth_rate=0.2)

    # /24 最多 253 台设备，254 台需要 /23，低于允许的最小掩码
    with pytest.raises(IpamInsufficientCapacity):
        calculate_prefix(254, growth_rate=0)
    with pytest.raises(IpamInsufficientCapacity):
        calculate_prefix(200, reserved_count=100)


def test_invalid_calculation_inputs_rejected() -> None:
    with pytest.raises(IpamInvalidRequest):
        calculate_prefix(-1)
    with pytest.raises(IpamInvalidRequest):
        calculate_prefix(10, growth_rate=-0.1)
    with pytest.raises(IpamInvalidRequest):
        calculate_prefix(10, growth_rate=2)
    with pytest.raises(IpamInvalidRequest):
        calculate_prefix(10, reserved_count=-1)
    with pytest.raises(IpamInvalidRequest):
        calculate_prefix(10, min_prefix=31, max_prefix=30)


@pytest.mark.parametrize("cidr", ["10.0.0.0/31", "10.0.0.1/32"])
def test_special_masks_rejected(cidr: str) -> None:
    with pytest.raises(IpamInvalidRequest) as excinfo:
        build_subnet_details(cidr)
    assert excinfo.value.code == "IPAM_INVALID_REQUEST"


def test_unaligned_cidr_rejected() -> None:
    with pytest.raises(IpamInvalidRequest):
        build_subnet_details("10.0.0.1/24")


def test_last_usable_gateway_strategy() -> None:
    details = build_subnet_details("10.10.1.0/28", gateway_strategy="LAST_USABLE")
    assert details.gateway_ip == "10.10.1.14"
    assert details.usable_start == "10.10.1.1"
    assert details.usable_end == "10.10.1.13"


def test_unknown_gateway_strategy_rejected() -> None:
    with pytest.raises(IpamInvalidRequest):
        build_subnet_details("10.10.1.0/28", gateway_strategy="RANDOM")


def test_slash_30_keeps_single_device_address() -> None:
    details = build_subnet_details("10.10.1.0/30")
    assert details.total_addresses == 4
    assert details.usable_count == 2
    assert details.gateway_ip == "10.10.1.1"
    assert details.usable_start == "10.10.1.2"
    assert details.usable_end == "10.10.1.2"
    assert details.device_capacity == 1
