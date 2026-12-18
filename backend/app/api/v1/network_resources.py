"""网络资源接口：网络域、地址池、VLAN、网段、IP 地址与绑定。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.network_resources import (
    AddressBind,
    AddressCreate,
    AddressRelease,
    AddressUpdate,
    DomainCreate,
    DomainUpdate,
    PoolCreate,
    PoolUpdate,
    PrefixCreate,
    PrefixUpdate,
    VlanCreate,
    VlanUpdate,
)
from app.schemas.pagination import PageParams
from app.services.network.addresses import (
    bind_address,
    create_address,
    get_address_detail,
    list_addresses,
    release_address,
    update_address,
)
from app.services.network.domains import (
    create_domain,
    domain_options,
    list_domains,
    network_summary,
    update_domain,
)
from app.services.network.pools import (
    create_pool,
    get_pool_detail,
    list_pools,
    pool_options,
    update_pool,
)
from app.services.network.prefixes import (
    create_prefix,
    get_prefix_detail,
    list_prefixes,
    prefix_options,
    prefix_summary,
    update_prefix,
)
from app.services.network.vlans import create_vlan, list_vlans, update_vlan, vlan_options

router = APIRouter(prefix="/ipam", tags=["ipam-resources"])

PoolStatus = Literal["ACTIVE", "RESERVED", "DISABLED"]
VlanStatus = Literal["AVAILABLE", "IN_USE", "RESERVED", "DISABLED"]
PrefixRole = Literal["PRIMARY", "SUB"]
PrefixStatus = Literal["PLANNED", "PENDING_NETWORK", "ACTIVE", "DISABLED"]
AddressStatus = Literal["AVAILABLE", "RESERVED", "ASSIGNED", "RELEASED"]


# ===== 网络域 =====
@router.get("/domains", summary="网络域列表（分页）")
def list_domains_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: Literal["ACTIVE", "DISABLED"] | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_domains(db, params=params, keyword=keyword, status=status).as_dict()


@router.post("/domains", status_code=201, summary="新建网络域")
def create_domain_api(
    payload: DomainCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_domain(db, payload, operator=user.username)
    db.commit()
    return result


@router.patch("/domains/{domain_id}", summary="更新网络域")
def update_domain_api(
    domain_id: UUID,
    payload: DomainUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_domain(db, domain_id, payload, operator=user.username)
    db.commit()
    return result


@router.get("/domains/options", summary="网络域下拉选项")
def domain_options_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return domain_options(db)


# ===== 地址池 =====
@router.get("/pools", summary="地址池列表（分页）")
def list_pools_api(
    keyword: str | None = Query(default=None, max_length=100),
    network_domain_id: UUID | None = Query(default=None),
    status: PoolStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_pools(
        db,
        params=params,
        keyword=keyword,
        network_domain_id=network_domain_id,
        status=status,
    ).as_dict()


@router.post("/pools", status_code=201, summary="新建地址池（同网络域不重叠）")
def create_pool_api(
    payload: PoolCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_pool(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/pools/options", summary="地址池下拉选项")
def pool_options_api(
    network_domain_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return pool_options(db, network_domain_id=network_domain_id)


@router.get("/pools/{pool_id}", summary="地址池详情")
def pool_detail_api(
    pool_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_pool_detail(db, pool_id)


@router.patch("/pools/{pool_id}", summary="更新地址池")
def update_pool_api(
    pool_id: UUID,
    payload: PoolUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_pool(db, pool_id, payload, operator=user.username)
    db.commit()
    return result


# ===== VLAN =====
@router.get("/vlans", summary="VLAN 列表（分页）")
def list_vlans_api(
    keyword: str | None = Query(default=None, max_length=100),
    network_domain_id: UUID | None = Query(default=None),
    status: VlanStatus | None = Query(default=None),
    vlan_id: int | None = Query(default=None, ge=1, le=4094),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_vlans(
        db,
        params=params,
        keyword=keyword,
        network_domain_id=network_domain_id,
        status=status,
        vlan_id=vlan_id,
    ).as_dict()


@router.post("/vlans", status_code=201, summary="新建 VLAN（同网络域唯一）")
def create_vlan_api(
    payload: VlanCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_vlan(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/vlans/options", summary="VLAN 下拉选项")
def vlan_options_api(
    network_domain_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return vlan_options(db, network_domain_id=network_domain_id)


@router.patch("/vlans/{vlan_id}", summary="更新 VLAN")
def update_vlan_api(
    vlan_id: UUID,
    payload: VlanUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_vlan(db, vlan_id, payload, operator=user.username)
    db.commit()
    return result


# ===== 网段 =====
@router.get("/prefixes", summary="网段列表（分页，含容量）")
def list_prefixes_api(
    keyword: str | None = Query(default=None, max_length=100),
    pool_id: UUID | None = Query(default=None),
    site_id: UUID | None = Query(default=None),
    vlan_id: UUID | None = Query(default=None),
    role: PrefixRole | None = Query(default=None),
    status: PrefixStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_prefixes(
        db,
        params=params,
        keyword=keyword,
        pool_id=pool_id,
        site_id=site_id,
        vlan_id=vlan_id,
        role=role,
        status=status,
    ).as_dict()


@router.post("/prefixes", status_code=201, summary="新建网段（默认不重叠）")
def create_prefix_api(
    payload: PrefixCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_prefix(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/prefixes/options", summary="网段下拉选项")
def prefix_options_api(
    pool_id: UUID | None = Query(default=None),
    site_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> list[dict]:
    return prefix_options(db, pool_id=pool_id, site_id=site_id)


@router.get("/prefixes/summary", summary="网段与 IP 状态统计")
def prefix_summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return prefix_summary(db)


@router.get("/prefixes/{prefix_id}", summary="网段详情（含容量）")
def prefix_detail_api(
    prefix_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_prefix_detail(db, prefix_id)


@router.patch("/prefixes/{prefix_id}", summary="更新网段")
def update_prefix_api(
    prefix_id: UUID,
    payload: PrefixUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_prefix(db, prefix_id, payload, operator=user.username)
    db.commit()
    return result


# ===== IP 地址 =====
@router.get("/addresses", summary="IP 地址列表（分页）")
def list_addresses_api(
    keyword: str | None = Query(default=None, max_length=100),
    prefix_id: UUID | None = Query(default=None),
    status: AddressStatus | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_addresses(db, params=params, keyword=keyword, prefix_id=prefix_id, status=status).as_dict()


@router.post("/addresses", status_code=201, summary="登记 IP 地址")
def create_address_api(
    payload: AddressCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = create_address(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/addresses/{address_id}", summary="IP 详情（含绑定与历史）")
def address_detail_api(
    address_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_address_detail(db, address_id)


@router.patch("/addresses/{address_id}", summary="更新 IP 状态与说明")
def update_address_api(
    address_id: UUID,
    payload: AddressUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    result = update_address(db, address_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/addresses/{address_id}/bind", summary="IP 绑定资产")
def bind_address_api(
    address_id: UUID,
    payload: AddressBind,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = bind_address(db, address_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/addresses/{address_id}/release", summary="IP 解绑")
def release_address_api(
    address_id: UUID,
    payload: AddressRelease,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = release_address(db, address_id, payload, operator=user.username)
    db.commit()
    return result


# ===== 总览 =====
@router.get("/summary", summary="网络资源数量总览")
def summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return network_summary(db)
