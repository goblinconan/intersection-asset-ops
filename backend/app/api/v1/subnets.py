"""地址段接口：查询、Sub 扩容预览/落库与网络实施确认。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.errors import NotFoundError
from app.core.security import OPERATION_ROLES, PLANNING_ROLES, UserContext
from app.db import get_db
from app.models import Intersection, IntersectionNetwork, Subnet
from app.schemas.ipam import ActivationRequest, SupplementRequest
from app.schemas.operations import ReservationCreateRequest, ReservationReleaseRequest
from app.schemas.pagination import PageParams
from app.services.catalog.resources import get_subnet_detail, list_subnets
from app.services.ipam.audit import record as record_audit
from app.services.ipam.errors import IpamConflict
from app.services.ipam.reservations import create_reservation, release_reservation
from app.services.ipam.supplement import (
    activate_subnet,
    create_supplement,
    plan_supplement,
)

router = APIRouter(prefix="/subnets", tags=["subnets"])

SubnetStatus = Literal["PLANNED", "PENDING_NETWORK", "ACTIVE", "DISABLED"]
SubnetType = Literal["PRIMARY", "SUB"]


@router.get("", summary="地址段列表（分页）")
def list_api(
    keyword: str | None = Query(default=None, max_length=100, description="CIDR 或地址段编号"),
    intersection_id: UUID | None = Query(default=None),
    network_domain_id: UUID | None = Query(default=None),
    pool_id: UUID | None = Query(default=None),
    subnet_type: SubnetType | None = Query(default=None),
    status: SubnetStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    page = list_subnets(
        db,
        params=params,
        keyword=keyword,
        intersection_id=intersection_id,
        network_domain_id=network_domain_id,
        pool_id=pool_id,
        subnet_type=subnet_type,
        status=status,
    )
    return page.as_dict()


@router.get("/{subnet_id}", summary="地址段详情（含保留地址与设备绑定）")
def detail_api(
    subnet_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_subnet_detail(db, subnet_id)


@router.post("/{subnet_id}/reservations", summary="新增保留地址")
def add_reservation(
    subnet_id: UUID,
    payload: ReservationCreateRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = create_reservation(
        db,
        subnet_id,
        ip_address=payload.ip_address,
        reason=payload.reason,
        operator=user.username,
    )
    db.commit()
    return result


@router.post("/{subnet_id}/reservations/{reservation_id}/release", summary="释放保留地址")
def release_reserved_address(
    subnet_id: UUID,
    reservation_id: UUID,
    payload: ReservationReleaseRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = release_reservation(
        db,
        subnet_id,
        reservation_id,
        reason=payload.reason,
        operator=user.username,
    )
    db.commit()
    return result


@router.post("/{subnet_id}/supplements", summary="新增 Sub 补充地址段（默认等待网络实施）")
def add_supplement(
    subnet_id: UUID,
    payload: SupplementRequest,
    dry_run: bool = Query(default=False, description="仅预览扩容方案，不落库"),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    subnet = db.get(Subnet, subnet_id)
    if subnet is None:
        raise NotFoundError("地址段不存在", details={"subnet_id": str(subnet_id)})
    if subnet.status == "DISABLED":
        raise IpamConflict(
            "停用的地址段不能扩容", details={"subnet_id": str(subnet.id), "status": subnet.status}
        )
    network = db.get(IntersectionNetwork, subnet.network_id)
    if network is None:
        raise IpamConflict("地址段所属路口网络不存在", details={"subnet_id": str(subnet.id)})
    intersection = db.get(Intersection, network.intersection_id)
    if intersection is None:
        raise IpamConflict("地址段所属路口不存在", details={"network_id": str(network.id)})

    plan = plan_supplement(
        db,
        network=network,
        anchor=subnet,
        intersection_code=intersection.code,
        device_count=payload.device_count,
        growth_rate=payload.growth_rate,
    )
    if dry_run:
        return {**plan.as_dict(), "dry_run": True}

    created = create_supplement(
        db,
        network=network,
        plan=plan,
        reason=payload.reason,
        created_by=user.username,
    )
    record_audit(
        db,
        operator=user.username,
        operation_type="EXPAND",
        business_type="subnet",
        business_id=str(created.id),
        new_value={
            "network_id": str(network.id),
            "subnet_code": created.subnet_code,
            "cidr": created.cidr,
            "gateway_ip": created.gateway_ip,
            "vlan_id": plan.vlan_number,
            "device_count": payload.device_count,
            "remaining_capacity": plan.remaining_capacity,
        },
        reason=payload.reason,
    )
    db.commit()
    return {
        **plan.as_dict(),
        "dry_run": False,
        "created": {
            "subnet_id": str(created.id),
            "subnet_code": created.subnet_code,
            "status": created.status,
        },
    }


@router.post("/{subnet_id}/activate", summary="确认网络实施完成，地址段转 ACTIVE")
def activate(
    subnet_id: UUID,
    payload: ActivationRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    subnet = db.get(Subnet, subnet_id)
    if subnet is None:
        raise NotFoundError("地址段不存在", details={"subnet_id": str(subnet_id)})
    previous_status = subnet.status
    network = activate_subnet(db, subnet)
    record_audit(
        db,
        operator=user.username,
        operation_type="UPDATE",
        business_type="subnet",
        business_id=str(subnet.id),
        old_value={"status": previous_status},
        new_value={
            "status": subnet.status,
            "network_status": network.status if network is not None else None,
        },
        reason=payload.note or "网络实施确认",
    )
    db.commit()
    return {
        "subnet_id": str(subnet.id),
        "status": subnet.status,
        "network_id": str(network.id) if network is not None else None,
        "network_status": network.status if network is not None else None,
    }
