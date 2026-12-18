"""P2 网络资源与拓扑接口测试：网络域、地址池、VLAN、网段、IP 绑定与链路。"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.main import app
from app.models import Asset, IpamAddressPool, IpamIpAddress, IpamNetworkDomain, IpamPrefix

API = "/api/v1"


@pytest.fixture
def api(db_session: Session):
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _client_for(db_session: Session, roles: set[str]) -> TestClient:
    user = UserContext(
        subject=f"test-{'-'.join(sorted(roles)).lower()}",
        username="tester",
        display_name="测试用户",
        email=None,
        roles=frozenset(roles),
        expires_at=0,
    )
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


@pytest.fixture
def viewer_api(db_session: Session):
    client = _client_for(db_session, {"VIEWER"})
    try:
        with client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def ops_api(db_session: Session):
    client = _client_for(db_session, {"OPS"})
    try:
        with client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _create_domain(api: TestClient, name: str = "测试网络域") -> dict:
    resp = api.post(f"{API}/ipam/domains", json={"code": f"DOM-{_suffix()}", "name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_pool(api: TestClient, domain_id: str, cidr: str = "10.10.0.0/16") -> dict:
    resp = api.post(
        f"{API}/ipam/pools",
        json={
            "network_domain_id": domain_id,
            "code": f"POOL-{_suffix()}",
            "name": "测试地址池",
            "cidr": cidr,
        },
    )
    return resp


def _create_vlan(api: TestClient, domain_id: str, vlan_id: int = 100, **overrides) -> dict:
    payload = {"network_domain_id": domain_id, "vlan_id": vlan_id, "name": "测试 VLAN"}
    payload.update(overrides)
    return api.post(f"{API}/ipam/vlans", json=payload)


def _create_prefix(api: TestClient, pool_id: str, cidr: str = "10.10.10.0/24", **overrides) -> dict:
    payload = {"pool_id": pool_id, "prefix": cidr, "role": "PRIMARY", "sequence": 0}
    payload.update(overrides)
    resp = api.post(f"{API}/ipam/prefixes", json=payload)
    return resp


def _create_asset(api: TestClient) -> dict:
    resp = api.post(
        f"{API}/assets",
        json={"asset_no": f"AS-{_suffix()}", "name": "拓扑测试资产"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _db_asset(db: Session) -> Asset:
    asset = Asset(asset_no=f"AS-{_suffix()}", name="数据库资产", status="DRAFT")
    db.add(asset)
    db.flush()
    return asset


def _db_address_chain(db: Session) -> tuple[IpamNetworkDomain, IpamAddressPool, IpamPrefix, IpamIpAddress]:
    domain = IpamNetworkDomain(code=f"DOM-{_suffix()}", name="数据库网络域")
    db.add(domain)
    db.flush()
    pool = IpamAddressPool(
        network_domain_id=domain.id,
        code=f"POOL-{_suffix()}",
        name="数据库地址池",
        cidr="10.99.0.0/16",
        prefix_length=16,
        address_family=4,
    )
    db.add(pool)
    db.flush()
    prefix = IpamPrefix(
        pool_id=pool.id,
        prefix="10.99.1.0/24",
        prefix_length=24,
        role="PRIMARY",
        sequence=0,
        status="ACTIVE",
    )
    db.add(prefix)
    db.flush()
    address = IpamIpAddress(prefix_id=prefix.id, address="10.99.1.10", status="AVAILABLE")
    db.add(address)
    db.flush()
    return domain, pool, prefix, address


def test_domain_crud(api: TestClient):
    domain = _create_domain(api)
    assert domain["status"] == "ACTIVE"

    duplicate = api.post(f"{API}/ipam/domains", json={"code": domain["code"], "name": "重复网络域"})
    assert duplicate.status_code == 409

    updated = api.patch(f"{API}/ipam/domains/{domain['id']}", json={"name": "更名网络域"})
    assert updated.status_code == 200
    assert updated.json()["name"] == "更名网络域"

    listing = api.get(f"{API}/ipam/domains", params={"keyword": domain["code"]})
    assert listing.json()["total"] == 1

    options = api.get(f"{API}/ipam/domains/options")
    assert options.status_code == 200
    assert any(item["code"] == domain["code"] for item in options.json())

    summary = api.get(f"{API}/ipam/summary")
    assert summary.status_code == 200
    assert summary.json()["domains"] >= 1


def test_pool_overlap_and_domain_isolation(api: TestClient):
    domain = _create_domain(api)
    first = _create_pool(api, domain["id"], "10.20.0.0/16")
    assert first.status_code == 201, first.text
    assert first.json()["prefix_length"] == 16

    overlap = _create_pool(api, domain["id"], "10.20.0.0/17")
    assert overlap.status_code == 409
    assert overlap.json()["error"]["code"] == "CONFLICT"

    other_domain = _create_domain(api, "第二网络域")
    same_cidr = _create_pool(api, other_domain["id"], "10.20.0.0/16")
    assert same_cidr.status_code == 201, same_cidr.text

    tiny_mask = _create_pool(api, domain["id"], "10.30.0.0/31")
    assert tiny_mask.status_code == 422

    missing_domain = api.post(
        f"{API}/ipam/pools",
        json={
            "network_domain_id": str(uuid.uuid4()),
            "code": f"POOL-{_suffix()}",
            "name": "孤立地址池",
            "cidr": "10.40.0.0/16",
        },
    )
    assert missing_domain.status_code == 404


def test_vlan_unique_per_domain(api: TestClient):
    domain = _create_domain(api)
    first = _create_vlan(api, domain["id"], 120)
    assert first.status_code == 201, first.text

    duplicate = _create_vlan(api, domain["id"], 120)
    assert duplicate.status_code == 409

    other_domain = _create_domain(api, "VLAN 第二域")
    allowed = _create_vlan(api, other_domain["id"], 120)
    assert allowed.status_code == 201, allowed.text

    locked = _create_vlan(api, domain["id"], 130, locked=True)
    assert locked.status_code == 201
    forbidden = api.patch(f"{API}/ipam/vlans/{locked.json()['id']}", json={"status": "IN_USE"})
    assert forbidden.status_code == 409

    options = api.get(f"{API}/ipam/vlans/options", params={"network_domain_id": domain["id"]})
    assert options.status_code == 200
    assert len(options.json()) == 2


def test_prefix_capacity_and_overlap(api: TestClient):
    domain = _create_domain(api)
    pool = _create_pool(api, domain["id"], "10.50.0.0/16").json()
    prefix = _create_prefix(api, pool["id"], "10.50.1.0/24", gateway="10.50.1.1", status="ACTIVE")
    assert prefix.status_code == 201, prefix.text
    payload = prefix.json()
    assert payload["capacity"]["usable"] == 254
    assert payload["capacity"]["available"] == 254

    overlap = _create_prefix(api, pool["id"], "10.50.0.0/17", sequence=1)
    assert overlap.status_code == 409

    bad_gateway = _create_prefix(api, pool["id"], "10.50.2.0/24", gateway="10.60.0.1", sequence=2)
    assert bad_gateway.status_code == 422

    inside = _create_prefix(api, pool["id"], "10.50.3.0/24", sequence=3)
    assert inside.status_code == 201, inside.text

    outside = _create_prefix(api, pool["id"], "10.60.3.0/24", sequence=4)
    assert outside.status_code == 422

    detail = api.get(f"{API}/ipam/prefixes/{payload['id']}")
    assert detail.status_code == 200
    assert detail.json()["vlan_id"] is None

    summary = api.get(f"{API}/ipam/prefixes/summary")
    assert summary.status_code == 200
    assert summary.json()["by_role"]["PRIMARY"] >= 2


def test_address_bind_release_history(api: TestClient):
    domain = _create_domain(api)
    pool = _create_pool(api, domain["id"], "10.70.0.0/16").json()
    prefix = _create_prefix(api, pool["id"], "10.70.1.0/24", status="ACTIVE").json()
    asset = _create_asset(api)

    created = api.post(
        f"{API}/ipam/addresses",
        json={"prefix_id": prefix["id"], "address": "10.70.1.10"},
    )
    assert created.status_code == 201, created.text
    address = created.json()
    assert address["status"] == "AVAILABLE"

    duplicate = api.post(
        f"{API}/ipam/addresses",
        json={"prefix_id": prefix["id"], "address": "10.70.1.10"},
    )
    assert duplicate.status_code == 409

    outside = api.post(
        f"{API}/ipam/addresses",
        json={"prefix_id": prefix["id"], "address": "10.71.1.10"},
    )
    assert outside.status_code == 422

    bind = api.post(
        f"{API}/ipam/addresses/{address['id']}/bind",
        json={"asset_id": asset["id"], "note": "首次绑定"},
    )
    assert bind.status_code == 200, bind.text
    assert bind.json()["status"] == "ASSIGNED"
    assert bind.json()["active_binding"]["asset_id"] == asset["id"]

    bind_again = api.post(f"{API}/ipam/addresses/{address['id']}/bind", json={"asset_id": asset["id"]})
    assert bind_again.status_code == 409

    release = api.post(f"{API}/ipam/addresses/{address['id']}/release", json={"note": "退网"})
    assert release.status_code == 200, release.text
    assert release.json()["status"] == "RELEASED"
    actions = [item["action"] for item in release.json()["history"]]
    assert {"BIND", "UNBIND"} <= set(actions)

    rebind = api.post(f"{API}/ipam/addresses/{address['id']}/bind", json={"asset_id": asset["id"]})
    assert rebind.status_code == 200
    actions = [item["action"] for item in rebind.json()["history"]]
    assert "REBIND" in actions
    assert len(rebind.json()["bindings"]) == 2

    listing = api.get(f"{API}/ipam/addresses", params={"prefix_id": prefix["id"], "status": "ASSIGNED"})
    assert listing.json()["total"] == 1


def test_topology_interfaces_links_and_graph(api: TestClient):
    first_asset = _create_asset(api)
    second_asset = _create_asset(api)

    interface = api.post(
        f"{API}/topology/interfaces",
        json={"asset_id": first_asset["id"], "name": "Gi0/1", "speed_mbps": 1000},
    )
    assert interface.status_code == 201, interface.text
    peer = api.post(
        f"{API}/topology/interfaces",
        json={"asset_id": second_asset["id"], "name": "Gi0/1", "speed_mbps": 1000},
    )
    assert peer.status_code == 201, peer.text

    duplicate = api.post(
        f"{API}/topology/interfaces",
        json={"asset_id": first_asset["id"], "name": "Gi0/1"},
    )
    assert duplicate.status_code == 409

    self_link = api.post(
        f"{API}/topology/links",
        json={
            "a_interface_id": interface.json()["id"],
            "b_interface_id": interface.json()["id"],
        },
    )
    assert self_link.status_code == 422

    link = api.post(
        f"{API}/topology/links",
        json={"a_interface_id": interface.json()["id"], "b_interface_id": peer.json()["id"]},
    )
    assert link.status_code == 201, link.text
    assert link.json()["a_interface_name"] == "Gi0/1"

    duplicate_link = api.post(
        f"{API}/topology/links",
        json={"a_interface_id": peer.json()["id"], "b_interface_id": interface.json()["id"]},
    )
    assert duplicate_link.status_code == 409

    graph = api.get(f"{API}/topology/graph")
    assert graph.status_code == 200
    payload = graph.json()
    assert len(payload["nodes"]) == 2
    assert len(payload["edges"]) == 1
    assert payload["edges"][0]["source_interface"] == "Gi0/1"

    listing = api.get(f"{API}/topology/links")
    assert listing.json()["total"] == 1


def test_viewer_read_only(viewer_api: TestClient):
    read = viewer_api.get(f"{API}/ipam/domains")
    assert read.status_code == 200

    denied = viewer_api.post(f"{API}/ipam/domains", json={"code": f"DOM-{_suffix()}", "name": "越权网络域"})
    assert denied.status_code == 403


def test_ops_can_bind_but_not_plan(db_session: Session, ops_api: TestClient):
    _, _, _, address = _db_address_chain(db_session)
    asset = _db_asset(db_session)

    ops_denied = ops_api.post(f"{API}/ipam/domains", json={"code": f"DOM-{_suffix()}", "name": "运维建域"})
    assert ops_denied.status_code == 403

    bound = ops_api.post(f"{API}/ipam/addresses/{address.id}/bind", json={"asset_id": str(asset.id)})
    assert bound.status_code == 200, bound.text
    assert bound.json()["status"] == "ASSIGNED"
