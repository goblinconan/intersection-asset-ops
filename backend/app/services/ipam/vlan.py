"""VLAN 分配：域内唯一、区间约束、保留与锁定保护。"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Vlan
from app.services.ipam.errors import IpamConflict, IpamInsufficientCapacity, IpamInvalidRequest
from app.services.ipam.params import get_vlan_range

# 已占用、保留、禁用的 VLAN 不允许再次自动分配
BLOCKING_STATUSES = ("IN_USE", "RESERVED", "DISABLED")


def _rows(db: Session, domain_id: uuid.UUID) -> dict[int, Vlan]:
    rows = db.scalars(select(Vlan).where(Vlan.network_domain_id == domain_id).order_by(Vlan.vlan_id)).all()
    return {row.vlan_id: row for row in rows}


def _validate_vlan_id(vlan_id: int | None) -> int:
    if not isinstance(vlan_id, int) or isinstance(vlan_id, bool) or not 1 <= vlan_id <= 4094:
        raise IpamInvalidRequest("手工指定的 VLAN 必须在 1~4094 之间", details={"vlan_id": vlan_id})
    return vlan_id


def _auto_candidate(existing: dict[int, Vlan], low: int, high: int) -> int | None:
    for candidate in range(low, high + 1):
        row = existing.get(candidate)
        if row is None:
            return candidate
        # 历史规划遗留的 AVAILABLE 记录可复用，但锁定记录代表已实施，不能改动
        if row.status == "AVAILABLE" and not row.locked:
            return candidate
    return None


def find_available_vlan_id(
    db: Session, domain_id: uuid.UUID, *, low: int | None = None, high: int | None = None
) -> int:
    """在指定区间内取最小的可用 VLAN。"""
    range_low, range_high = get_vlan_range(db) if low is None or high is None else (low, high)
    candidate = _auto_candidate(_rows(db, domain_id), range_low, range_high)
    if candidate is None:
        raise IpamInsufficientCapacity(
            f"网络域内 {range_low}-{range_high} 区间已无可用 VLAN，请扩容 VLAN 区间或释放占用",
            details={"network_domain_id": str(domain_id), "range": [range_low, range_high]},
        )
    return candidate


def preview_vlan(
    db: Session,
    domain_id: uuid.UUID,
    *,
    mode: str = "AUTO",
    vlan_id: int | None = None,
) -> tuple[int, bool]:
    """只读推演 VLAN 分配结果，返回 (VLAN ID, 是否新建记录)。"""
    mode = (mode or "AUTO").upper()
    existing = _rows(db, domain_id)
    if mode == "AUTO":
        range_low, range_high = get_vlan_range(db)
        candidate = _auto_candidate(existing, range_low, range_high)
        if candidate is None:
            raise IpamInsufficientCapacity(
                f"网络域内 {range_low}-{range_high} 区间已无可用 VLAN，请扩容 VLAN 区间或释放占用",
                details={"network_domain_id": str(domain_id), "range": [range_low, range_high]},
            )
        return candidate, candidate not in existing

    if mode != "EXPLICIT":
        raise IpamInvalidRequest(
            f"VLAN 分配模式非法：{mode}，仅支持 AUTO/EXPLICIT", details={"vlan_mode": mode}
        )

    target = _validate_vlan_id(vlan_id)
    row = existing.get(target)
    if row is not None:
        if row.status in BLOCKING_STATUSES:
            raise IpamConflict(
                f"VLAN {target} 在该网络域已被占用（状态 {row.status}）",
                details={"vlan_id": target, "status": row.status, "locked": row.locked},
            )
        if row.locked:
            raise IpamConflict(
                f"VLAN {target} 已锁定，不能通过规划修改", details={"vlan_id": target, "locked": True}
            )
        return target, False
    return target, True


def allocate_vlan(
    db: Session,
    domain_id: uuid.UUID,
    *,
    mode: str = "AUTO",
    vlan_id: int | None = None,
    vlan_name: str | None = None,
) -> tuple[Vlan, bool]:
    """在事务内落库 VLAN 占用，返回 (VLAN 记录, 是否新建)。"""
    chosen, is_new = preview_vlan(db, domain_id, mode=mode, vlan_id=vlan_id)
    if is_new:
        vlan = Vlan(
            network_domain_id=domain_id,
            vlan_id=chosen,
            vlan_name=vlan_name or f"VLAN{chosen}",
            status="IN_USE",
        )
        db.add(vlan)
        db.flush()
        return vlan, True

    vlan = db.scalar(
        select(Vlan).where(Vlan.network_domain_id == domain_id, Vlan.vlan_id == chosen).with_for_update()
    )
    if vlan is None:  # 边界：预览与落库之间记录被删除，按新建处理
        vlan = Vlan(
            network_domain_id=domain_id,
            vlan_id=chosen,
            vlan_name=vlan_name or f"VLAN{chosen}",
            status="IN_USE",
        )
        db.add(vlan)
        db.flush()
        return vlan, True
    vlan.status = "IN_USE"
    if not vlan.vlan_name:
        vlan.vlan_name = vlan_name or f"VLAN{chosen}"
    db.flush()
    return vlan, False
