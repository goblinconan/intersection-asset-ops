"""平台概览：资源总量、状态分布、地址池占用与最近地址段。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Device,
    Intersection,
    IntersectionNetwork,
    IpPool,
    Subnet,
    Vlan,
)
from app.services.catalog.common import iso
from app.services.catalog.resources import pool_usage_overview


def _status_counts(db: Session, column) -> dict[str, int]:
    rows = db.execute(select(column, func.count()).group_by(column)).all()
    return {str(status): int(count) for status, count in rows}


def summary(db: Session) -> dict:
    intersection_by_status = _status_counts(db, Intersection.status)
    network_by_status = _status_counts(db, IntersectionNetwork.status)
    subnet_by_status = _status_counts(db, Subnet.status)
    device_by_status = _status_counts(db, Device.status)
    pool_by_status = _status_counts(db, IpPool.status)
    vlan_by_status = _status_counts(db, Vlan.status)

    subnet_by_type_rows = db.execute(
        select(Subnet.subnet_type, func.count(Subnet.id)).group_by(Subnet.subnet_type)
    ).all()

    recent_rows = db.execute(
        select(Subnet, Intersection)
        .join(IntersectionNetwork, Subnet.network_id == IntersectionNetwork.id)
        .join(Intersection, IntersectionNetwork.intersection_id == Intersection.id)
        .order_by(Subnet.created_at.desc())
        .limit(5)
    ).all()

    return {
        "intersections": {
            "total": sum(intersection_by_status.values()),
            "by_status": intersection_by_status,
        },
        "networks": {
            "total": sum(network_by_status.values()),
            "by_status": network_by_status,
        },
        "subnets": {
            "total": sum(subnet_by_status.values()),
            "by_status": subnet_by_status,
            "by_type": {str(kind): int(count) for kind, count in subnet_by_type_rows},
        },
        "devices": {
            "total": sum(device_by_status.values()),
            "by_status": device_by_status,
        },
        "vlans": {
            "total": sum(vlan_by_status.values()),
            "by_status": vlan_by_status,
        },
        "pools": {
            "total": sum(pool_by_status.values()),
            "by_status": pool_by_status,
            "top_usage": pool_usage_overview(db, limit=5),
        },
        "recent_subnets": [
            {
                "id": str(subnet.id),
                "subnet_code": subnet.subnet_code,
                "cidr": str(subnet.cidr),
                "subnet_type": subnet.subnet_type,
                "status": subnet.status,
                "created_at": iso(subnet.created_at),
                "intersection": {
                    "id": str(intersection.id),
                    "code": intersection.code,
                    "name": intersection.name,
                },
            }
            for subnet, intersection in recent_rows
        ],
    }
