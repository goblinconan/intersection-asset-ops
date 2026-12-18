"""基础字典数据写入（幂等）：组织、区域、网络域、设备类型、系统参数。

约定：
- 以业务键（code / key）判重，已存在则跳过，不覆盖管理员后续修改；
- 系统参数只做初始化，后续调整由系统管理页面维护。
"""

import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import setup_logging
from app.db import SessionLocal
from app.models import DeviceType, NetworkDomain, Organization, Region, SystemConfig

logger = logging.getLogger("app.seeds")

ORGANIZATIONS = [{"code": "TJ-TRAFFIC", "name": "天津市公安交通管理局", "org_type": "GOV"}]

REGIONS = [
    {"code": "TJ", "name": "天津市", "level": 2, "parent": None},
    {"code": "TJ-HP", "name": "天津市·和平区", "level": 3, "parent": "TJ"},
    {"code": "TJ-NK", "name": "天津市·南开区", "level": 3, "parent": "TJ"},
    {"code": "TJ-HX", "name": "天津市·河西区", "level": 3, "parent": "TJ"},
]

NETWORK_DOMAINS = [
    {"code": "TRAFFIC-A", "name": "交通设备专网 A", "description": "一期主用设备专网"},
    {"code": "TRAFFIC-B", "name": "交通设备专网 B", "description": "预留扩容专网"},
]

DEVICE_TYPES = [
    {"code": "SIGNAL", "name": "信号机", "category": "CONTROL", "sort_order": 10},
    {"code": "E_POLICE", "name": "电子警察", "category": "ENFORCEMENT", "sort_order": 20},
    {"code": "CCTV", "name": "视频监控", "category": "VIDEO", "sort_order": 30},
    {"code": "FLOW_DETECTOR", "name": "交通流检测器", "category": "DETECTION", "sort_order": 40},
    {"code": "SWITCH", "name": "网络交换机", "category": "NETWORK", "sort_order": 50},
    {"code": "OTHER", "name": "其他设备", "category": "OTHER", "sort_order": 100},
]

SYSTEM_CONFIGS = [
    {
        "key": "ipam.growth_rate",
        "value": 0.2,
        "value_type": "NUMBER",
        "group_name": "ipam",
        "description": "子网规划预留扩容系数，默认 20%",
    },
    {
        "key": "ipam.gateway_strategy",
        "value": "FIRST_USABLE",
        "value_type": "STRING",
        "group_name": "ipam",
        "description": "网关地址策略：子网首个可用地址",
    },
    {
        "key": "ipam.subnet_prefix_range",
        "value": [24, 30],
        "value_type": "JSON",
        "group_name": "ipam",
        "description": "路口地址段允许的掩码范围，自动规划在此区间内取掩码",
    },
    {
        "key": "vlan.auto_range",
        "value": [100, 4000],
        "value_type": "JSON",
        "group_name": "vlan",
        "description": "VLAN 自动分配可用区间",
    },
    {
        "key": "import.max_rows",
        "value": 20000,
        "value_type": "INT",
        "group_name": "excel",
        "description": "单次 Excel 导入允许的最大数据行数",
    },
    {
        "key": "audit.retention_days",
        "value": 365,
        "value_type": "INT",
        "group_name": "audit",
        "description": "审计日志保留天数，0 表示永久保留",
    },
    {
        "key": "backup.retention_days",
        "value": 30,
        "value_type": "INT",
        "group_name": "backup",
        "description": "备份文件保留天数",
    },
]


@dataclass
class SeedResult:
    created: int = 0
    skipped: int = 0

    def merge(self, other: "SeedResult") -> None:
        self.created += other.created
        self.skipped += other.skipped

    def as_dict(self) -> dict[str, int]:
        return {"created": self.created, "skipped": self.skipped}


def _seed_organizations(db: Session) -> SeedResult:
    result = SeedResult()
    for item in ORGANIZATIONS:
        if db.scalar(select(Organization).where(Organization.code == item["code"])):
            result.skipped += 1
            continue
        db.add(Organization(**item))
        result.created += 1
    db.flush()
    return result


def _seed_regions(db: Session) -> SeedResult:
    result = SeedResult()
    by_code: dict[str, Region] = {}
    for item in REGIONS:
        existing = db.scalar(select(Region).where(Region.code == item["code"]))
        if existing:
            by_code[item["code"]] = existing
            result.skipped += 1
            continue
        parent = by_code.get(item["parent"]) if item["parent"] else None
        region = Region(
            code=item["code"],
            name=item["name"],
            level=item["level"],
            parent_id=parent.id if parent else None,
        )
        db.add(region)
        db.flush()
        by_code[item["code"]] = region
        result.created += 1
    return result


def _seed_network_domains(db: Session) -> SeedResult:
    result = SeedResult()
    for item in NETWORK_DOMAINS:
        if db.scalar(select(NetworkDomain).where(NetworkDomain.code == item["code"])):
            result.skipped += 1
            continue
        db.add(NetworkDomain(**item))
        result.created += 1
    db.flush()
    return result


def _seed_device_types(db: Session) -> SeedResult:
    result = SeedResult()
    for item in DEVICE_TYPES:
        if db.scalar(select(DeviceType).where(DeviceType.code == item["code"])):
            result.skipped += 1
            continue
        db.add(DeviceType(**item))
        result.created += 1
    db.flush()
    return result


def _seed_system_configs(db: Session) -> SeedResult:
    result = SeedResult()
    for item in SYSTEM_CONFIGS:
        if db.get(SystemConfig, item["key"]):
            result.skipped += 1
            continue
        db.add(SystemConfig(**item))
        result.created += 1
    db.flush()
    return result


def seed_all(db: Session) -> SeedResult:
    """写入全部基础字典数据，返回新增/跳过计数。"""
    result = SeedResult()
    for step in (
        _seed_organizations,
        _seed_regions,
        _seed_network_domains,
        _seed_device_types,
        _seed_system_configs,
    ):
        result.merge(step(db))
    return result


def main() -> None:
    setup_logging("INFO")
    with SessionLocal() as db:
        result = seed_all(db)
        db.commit()
    logger.info("基础数据初始化完成：新增 %d 条，跳过 %d 条", result.created, result.skipped)


if __name__ == "__main__":
    main()
