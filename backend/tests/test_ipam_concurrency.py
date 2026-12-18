"""并发分配验证：50 线程在同一地址池与网络域内规划，不允许出现重复 CIDR 或 VLAN。

该用例需要真实提交事务才能验证并发正确性，因此使用独立数据（B2C 前缀）直接操作
开发库，并在开始与结束时清理，不依赖事务回滚夹具。
"""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.models import Intersection, IpPool, NetworkDomain
from app.services.ipam.planner import commit_plan

TOKEN = uuid.uuid4().hex[:8]
# 所有测试数据共用 B2C 命名空间，便于清理失败运行遗留的数据
NAMESPACE = "B2C-"
CLEANUP_PATTERN = f"{NAMESPACE}%"
PREFIX = f"{NAMESPACE}{TOKEN}"
DOMAIN_CODE = f"{PREFIX}-DOM"
POOL_CODE = f"{PREFIX}-POOL"
POOL_CIDR = f"10.{int(TOKEN[:2], 16) % 40 + 200}.0.0/16"
WORKERS = 50
DEVICE_COUNT = 5


def _cleanup() -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                DELETE FROM audit_logs
                WHERE business_type = 'subnet'
                  AND business_id IN (
                      SELECT s.id::text
                      FROM subnets s
                      JOIN intersection_networks n ON s.network_id = n.id
                      JOIN intersections i ON n.intersection_id = i.id
                      WHERE i.code LIKE :prefix
                  )
                """
            ),
            {"prefix": CLEANUP_PATTERN},
        )
        conn.execute(text("DELETE FROM intersections WHERE code LIKE :prefix"), {"prefix": CLEANUP_PATTERN})
        # 路口网络随路口级联删除后，VLAN 仍由网络域约束引用，需显式清理
        conn.execute(
            text(
                """
                DELETE FROM vlans
                WHERE network_domain_id IN (
                    SELECT id FROM network_domains WHERE code LIKE :prefix
                )
                """
            ),
            {"prefix": CLEANUP_PATTERN},
        )
        conn.execute(text("DELETE FROM ip_pools WHERE code LIKE :prefix"), {"prefix": CLEANUP_PATTERN})
        conn.execute(text("DELETE FROM network_domains WHERE code LIKE :prefix"), {"prefix": CLEANUP_PATTERN})


def _setup() -> tuple[uuid.UUID, uuid.UUID, list[uuid.UUID]]:
    _cleanup()
    with SessionLocal() as db:
        domain = NetworkDomain(code=DOMAIN_CODE, name="并发测试专网")
        db.add(domain)
        db.flush()
        pool = IpPool(
            network_domain_id=domain.id,
            code=POOL_CODE,
            name="并发测试地址池",
            cidr=POOL_CIDR,
            prefix_length=16,
        )
        db.add(pool)
        db.flush()
        intersection_ids = []
        for index in range(WORKERS):
            intersection = Intersection(code=f"{PREFIX}-{index:03d}", name=f"并发路口 {index:03d}")
            db.add(intersection)
            db.flush()
            intersection_ids.append(intersection.id)
        db.commit()
        return domain.id, pool.id, intersection_ids


def _allocate(domain_id: uuid.UUID, pool_id: uuid.UUID, intersection_id: uuid.UUID) -> tuple[str, int]:
    with SessionLocal() as db:
        result = commit_plan(
            db,
            intersection_id=intersection_id,
            network_domain_id=domain_id,
            pool_id=pool_id,
            device_count=DEVICE_COUNT,
            operator="concurrency-test",
        )
        db.commit()
        return result["subnet"]["cidr"], result["vlan"]["vlan_id"]


def test_concurrent_planning_never_duplicates_cidr_or_vlan(db_available: bool) -> None:
    if not db_available:
        pytest.skip("PostgreSQL 不可用，先执行 make dev-up")

    domain_id, pool_id, intersection_ids = _setup()
    try:
        with ThreadPoolExecutor(max_workers=WORKERS) as executor:
            futures = [
                executor.submit(_allocate, domain_id, pool_id, intersection_id)
                for intersection_id in intersection_ids
            ]
            results = [future.result() for future in futures]

        cidrs = [cidr for cidr, _ in results]
        vlans = [vlan for _, vlan in results]

        assert len(results) == WORKERS
        assert len(set(cidrs)) == WORKERS, f"出现重复 CIDR：{sorted(cidrs)}"
        assert len(set(vlans)) == WORKERS, f"出现重复 VLAN：{sorted(vlans)}"

        with engine.connect() as conn:
            stored = conn.scalar(
                text(
                    """
                    SELECT count(*)
                    FROM subnets s
                    JOIN ip_pools p ON s.pool_id = p.id
                    WHERE p.code = :pool_code
                    """
                ),
                {"pool_code": POOL_CODE},
            )
            distinct = conn.scalar(
                text(
                    """
                    SELECT count(DISTINCT s.cidr)
                    FROM subnets s
                    JOIN ip_pools p ON s.pool_id = p.id
                    WHERE p.code = :pool_code
                    """
                ),
                {"pool_code": POOL_CODE},
            )
        assert stored == WORKERS
        assert distinct == WORKERS
    finally:
        _cleanup()
