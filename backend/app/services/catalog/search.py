"""全局搜索：按关键字同时检索路口、地址段、设备与设备 IP。"""

from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm import Session

from app.models import Device, DeviceIp, DeviceType, Intersection, IntersectionNetwork, Subnet, Vlan
from app.services.catalog.common import like, prefix_like, text
from app.services.catalog.devices import active_ip_subquery

MAX_LIMIT = 50


def global_search(db: Session, *, query: str, limit: int = 10) -> dict:
    keyword = query.strip()
    limit = max(1, min(limit, MAX_LIMIT))
    if not keyword:
        return {
            "query": keyword,
            "intersections": [],
            "subnets": [],
            "devices": [],
            "ip_bindings": [],
        }
    pattern = like(keyword)

    intersection_rows = db.scalars(
        select(Intersection)
        .where(or_(Intersection.code.ilike(pattern), Intersection.name.ilike(pattern)))
        .order_by(Intersection.code)
        .limit(limit)
    ).all()

    subnet_rows = db.execute(
        select(Subnet, Intersection, IntersectionNetwork, Vlan)
        .join(IntersectionNetwork, Subnet.network_id == IntersectionNetwork.id)
        .join(Intersection, IntersectionNetwork.intersection_id == Intersection.id)
        .join(Vlan, IntersectionNetwork.vlan_id == Vlan.id)
        .where(or_(cast(Subnet.cidr, String).ilike(pattern), Subnet.subnet_code.ilike(pattern)))
        .order_by(Subnet.subnet_code)
        .limit(limit)
    ).all()

    device_rows = db.execute(
        select(Device, DeviceType, Intersection, active_ip_subquery().label("ip_address"))
        .join(Intersection, Device.intersection_id == Intersection.id)
        .outerjoin(DeviceType, Device.device_type_id == DeviceType.id)
        .where(or_(Device.device_code.ilike(pattern), Device.device_name.ilike(pattern)))
        .order_by(Intersection.code, Device.device_code)
        .limit(limit)
    ).all()

    ip_rows = db.execute(
        select(DeviceIp, Device, Intersection, Subnet)
        .join(Device, DeviceIp.device_id == Device.id)
        .join(Intersection, Device.intersection_id == Intersection.id)
        .join(Subnet, DeviceIp.subnet_id == Subnet.id)
        .where(cast(DeviceIp.ip_address, String).ilike(prefix_like(keyword)))
        .order_by(DeviceIp.binding_status.desc(), DeviceIp.ip_address)
        .limit(limit)
    ).all()

    return {
        "query": keyword,
        "intersections": [
            {
                "id": str(item.id),
                "code": item.code,
                "name": item.name,
                "status": item.status,
            }
            for item in intersection_rows
        ],
        "subnets": [
            {
                "id": str(subnet.id),
                "subnet_code": subnet.subnet_code,
                "cidr": str(subnet.cidr),
                "gateway_ip": str(subnet.gateway_ip),
                "subnet_type": subnet.subnet_type,
                "status": subnet.status,
                "intersection": {
                    "id": str(intersection.id),
                    "code": intersection.code,
                    "name": intersection.name,
                },
                "vlan_id": vlan.vlan_id,
                "network_status": network.status,
            }
            for subnet, intersection, network, vlan in subnet_rows
        ],
        "devices": [
            {
                "id": str(device.id),
                "device_code": device.device_code,
                "device_name": device.device_name,
                "status": device.status,
                "device_type": (
                    {"id": str(device_type.id), "code": device_type.code, "name": device_type.name}
                    if device_type
                    else None
                ),
                "intersection": {
                    "id": str(intersection.id),
                    "code": intersection.code,
                    "name": intersection.name,
                },
                "ip_address": text(ip_address),
            }
            for device, device_type, intersection, ip_address in device_rows
        ],
        "ip_bindings": [
            {
                "id": str(binding.id),
                "ip_address": text(binding.ip_address),
                "binding_status": binding.binding_status,
                "device": {
                    "id": str(device.id),
                    "device_code": device.device_code,
                    "device_name": device.device_name,
                    "status": device.status,
                },
                "intersection": {
                    "id": str(intersection.id),
                    "code": intersection.code,
                    "name": intersection.name,
                },
                "subnet": {
                    "id": str(subnet.id),
                    "cidr": str(subnet.cidr),
                    "subnet_code": subnet.subnet_code,
                },
            }
            for binding, device, intersection, subnet in ip_rows
        ],
    }
