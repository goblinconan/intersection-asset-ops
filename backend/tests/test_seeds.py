from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DeviceType, NetworkDomain, Organization, Region, SystemConfig
from app.seeds import seed_all


def test_seed_all_is_idempotent(db_session: Session) -> None:
    # 开发库可能已执行过 seed，此处只要求重复执行不新增记录且总数不变
    first = seed_all(db_session)
    total_seed_rows = first.created + first.skipped
    assert total_seed_rows > 0
    counts_after_first = {
        model.__tablename__: db_session.scalar(select(func.count()).select_from(model))
        for model in (Organization, Region, NetworkDomain, DeviceType, SystemConfig)
    }

    second = seed_all(db_session)
    assert second.created == 0
    assert second.skipped == total_seed_rows

    counts_after_second = {
        model.__tablename__: db_session.scalar(select(func.count()).select_from(model))
        for model in (Organization, Region, NetworkDomain, DeviceType, SystemConfig)
    }
    assert counts_after_second == counts_after_first


def test_seed_provides_required_planning_configs(db_session: Session) -> None:
    seed_all(db_session)

    growth_rate = db_session.get(SystemConfig, "ipam.growth_rate")
    assert growth_rate is not None
    assert growth_rate.value == 0.2

    gateway_strategy = db_session.get(SystemConfig, "ipam.gateway_strategy")
    assert gateway_strategy is not None
    assert gateway_strategy.value == "FIRST_USABLE"

    domains = db_session.scalars(select(NetworkDomain.code)).all()
    assert "TRAFFIC-A" in domains
