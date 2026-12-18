"""读取 IPAM 相关系统参数，参数缺失或非法时回退到设计默认值。"""

from sqlalchemy.orm import Session

from app.models import SystemConfig

DEFAULT_GROWTH_RATE = 0.2
DEFAULT_GATEWAY_STRATEGY = "FIRST_USABLE"
DEFAULT_PREFIX_RANGE = (24, 30)
DEFAULT_VLAN_RANGE = (100, 4000)

GATEWAY_STRATEGIES = ("FIRST_USABLE", "LAST_USABLE")


def _value(db: Session, key: str) -> object:
    config = db.get(SystemConfig, key)
    return config.value if config is not None else None


def get_growth_rate(db: Session, override: float | None = None) -> float:
    """扩容系数：请求显式指定时优先，其次系统参数，最后使用默认 20%。"""
    if override is not None:
        return float(override)
    value = _value(db, "ipam.growth_rate")
    try:
        rate = float(value)
    except (TypeError, ValueError):
        return DEFAULT_GROWTH_RATE
    return rate if 0 <= rate <= 1 else DEFAULT_GROWTH_RATE


def get_gateway_strategy(db: Session) -> str:
    value = _value(db, "ipam.gateway_strategy")
    if isinstance(value, str) and value.upper() in GATEWAY_STRATEGIES:
        return value.upper()
    return DEFAULT_GATEWAY_STRATEGY


def get_prefix_range(db: Session) -> tuple[int, int]:
    value = _value(db, "ipam.subnet_prefix_range")
    if isinstance(value, list | tuple) and len(value) == 2:
        try:
            low, high = int(value[0]), int(value[1])
        except (TypeError, ValueError):
            return DEFAULT_PREFIX_RANGE
        if 8 <= low <= high <= 30:
            return low, high
    return DEFAULT_PREFIX_RANGE


def get_vlan_range(db: Session) -> tuple[int, int]:
    value = _value(db, "vlan.auto_range")
    if isinstance(value, list | tuple) and len(value) == 2:
        try:
            low, high = int(value[0]), int(value[1])
        except (TypeError, ValueError):
            return DEFAULT_VLAN_RANGE
        if 1 <= low <= high <= 4094:
            return low, high
    return DEFAULT_VLAN_RANGE
