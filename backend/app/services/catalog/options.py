"""下拉选项：前端表单与筛选器一次取齐所需字典与基础实体。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DeviceType, Intersection, IpPool, NetworkDomain, Region


def _base_options(db: Session) -> dict:
    domains = db.scalars(select(NetworkDomain).order_by(NetworkDomain.code)).all()
    device_types = db.scalars(select(DeviceType).order_by(DeviceType.sort_order, DeviceType.code)).all()
    regions = db.scalars(select(Region).order_by(Region.level, Region.code)).all()
    pools = db.scalars(select(IpPool).order_by(IpPool.code)).all()
    intersections = db.scalars(select(Intersection).order_by(Intersection.code).limit(1000)).all()
    return {
        "network_domains": [
            {"id": str(item.id), "code": item.code, "name": item.name, "status": item.status}
            for item in domains
        ],
        "device_types": [
            {
                "id": str(item.id),
                "code": item.code,
                "name": item.name,
                "category": item.category,
                "sort_order": item.sort_order,
            }
            for item in device_types
        ],
        "regions": [
            {
                "id": str(item.id),
                "code": item.code,
                "name": item.name,
                "level": item.level,
                "status": item.status,
            }
            for item in regions
        ],
        "pools": [
            {
                "id": str(item.id),
                "code": item.code,
                "name": item.name,
                "cidr": str(item.cidr),
                "prefix_length": item.prefix_length,
                "status": item.status,
                "network_domain_id": str(item.network_domain_id),
            }
            for item in pools
        ],
        "intersections": [
            {
                "id": str(item.id),
                "code": item.code,
                "name": item.name,
                "status": item.status,
                "region_id": str(item.region_id) if item.region_id else None,
            }
            for item in intersections
        ],
    }


def options_payload(db: Session) -> dict:
    return _base_options(db)
