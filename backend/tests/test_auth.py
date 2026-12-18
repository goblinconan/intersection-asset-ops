"""Keycloak 令牌校验与接口鉴权测试。"""

import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.core.errors import UnauthorizedError
from app.core.security import (
    TokenVerifier,
    decode_access_token,
    get_token_verifier,
)
from app.db import get_db
from app.main import app
from app.models import AuditLog
from tests.db_helpers import make_domain, make_intersection, make_pool


@pytest.fixture(scope="session")
def rsa_keys() -> tuple[str, str]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    public_pem = (
        private_key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode()
    )
    return private_pem, public_pem


def _claims(roles: tuple[str, ...] = ("VIEWER",), **overrides) -> dict:
    now = int(time.time())
    claims = {
        "sub": "4f6a1b8c-0000-0000-0000-000000000001",
        "preferred_username": "viewer",
        "name": "只读 用户",
        "email": "viewer@ipam.local",
        "iss": settings.keycloak_issuer,
        "aud": [settings.keycloak_audience, "account"],
        "azp": settings.keycloak_client_id,
        "iat": now,
        "exp": now + 300,
        "realm_access": {"roles": list(roles)},
    }
    claims.update(overrides)
    return claims


def _token(private_pem: str, roles: tuple[str, ...] = ("VIEWER",), **overrides) -> str:
    return jwt.encode(_claims(roles, **overrides), private_pem, algorithm="RS256")


def _decode(token: str, public_pem: str):
    return decode_access_token(
        token,
        key=public_pem,
        issuer=settings.keycloak_issuer,
        audience=settings.keycloak_audience,
        client_id=settings.keycloak_client_id,
    )


def test_decode_valid_token_maps_known_roles(rsa_keys: tuple[str, str]) -> None:
    private_pem, public_pem = rsa_keys
    token = _token(
        private_pem,
        roles=("viewer", "PLANNER", "UNKNOWN_ROLE"),
        resource_access={settings.keycloak_client_id: {"roles": ["OPS"]}},
    )

    user = _decode(token, public_pem)

    assert user.subject == "4f6a1b8c-0000-0000-0000-000000000001"
    assert user.username == "viewer"
    assert user.display_name == "只读 用户"
    assert user.email == "viewer@ipam.local"
    assert user.roles == frozenset({"VIEWER", "PLANNER", "OPS"})
    assert user.expires_at > int(time.time())


def test_expired_token_rejected(rsa_keys: tuple[str, str]) -> None:
    private_pem, public_pem = rsa_keys
    token = _token(private_pem, exp=int(time.time()) - 120)

    with pytest.raises(UnauthorizedError) as excinfo:
        _decode(token, public_pem)
    assert excinfo.value.status_code == 401
    assert excinfo.value.headers["WWW-Authenticate"].startswith("Bearer")


def test_wrong_audience_rejected(rsa_keys: tuple[str, str]) -> None:
    private_pem, public_pem = rsa_keys
    token = _token(private_pem, aud=["another-api"])

    with pytest.raises(UnauthorizedError):
        _decode(token, public_pem)


def test_wrong_issuer_rejected(rsa_keys: tuple[str, str]) -> None:
    private_pem, public_pem = rsa_keys
    token = _token(private_pem, iss="http://evil.example.com/realms/intersection-ipam")

    with pytest.raises(UnauthorizedError):
        _decode(token, public_pem)


def test_tampered_or_garbage_token_rejected(rsa_keys: tuple[str, str]) -> None:
    _, public_pem = rsa_keys
    with pytest.raises(UnauthorizedError):
        _decode("not-a-jwt", public_pem)


def test_verifier_accepts_static_key(rsa_keys: tuple[str, str]) -> None:
    private_pem, public_pem = rsa_keys
    verifier = TokenVerifier(
        issuer=settings.keycloak_issuer,
        audience=settings.keycloak_audience,
        client_id=settings.keycloak_client_id,
        jwks_url="http://127.0.0.1:1/not-used",
        signing_key=public_pem,
    )
    user = verifier.verify(_token(private_pem, roles=("PLANNER",)))
    assert user.roles == frozenset({"PLANNER"})


@pytest.fixture
def secured_api(monkeypatch: pytest.MonkeyPatch, db_session: Session, rsa_keys: tuple[str, str]):
    _, public_pem = rsa_keys
    monkeypatch.setattr(settings, "auth_enabled", True)
    verifier = TokenVerifier(
        issuer=settings.keycloak_issuer,
        audience=settings.keycloak_audience,
        client_id=settings.keycloak_client_id,
        jwks_url="http://127.0.0.1:1/not-used",
        signing_key=public_pem,
    )
    app.dependency_overrides[get_token_verifier] = lambda: verifier
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _plan_body() -> dict:
    return {
        "intersection_id": str(uuid.uuid4()),
        "network_domain_id": str(uuid.uuid4()),
        "pool_id": str(uuid.uuid4()),
        "device_count": 5,
    }


def test_missing_token_returns_401(secured_api: TestClient) -> None:
    response = secured_api.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_invalid_token_returns_401(secured_api: TestClient) -> None:
    response = secured_api.get("/api/v1/auth/me", headers={"Authorization": "Bearer broken-token"})
    assert response.status_code == 401


def test_me_returns_roles(secured_api: TestClient, rsa_keys: tuple[str, str]) -> None:
    private_pem, _ = rsa_keys
    token = _token(private_pem, roles=("PLANNER",))
    response = secured_api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["username"] == "viewer"
    assert response.json()["roles"] == ["PLANNER"]


def test_viewer_cannot_commit_plan(secured_api: TestClient, rsa_keys: tuple[str, str]) -> None:
    private_pem, _ = rsa_keys
    token = _token(private_pem, roles=("VIEWER",))
    response = secured_api.post(
        "/api/v1/ipam/plan/commit",
        json=_plan_body(),
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_ops_cannot_commit_plan(secured_api: TestClient, rsa_keys: tuple[str, str]) -> None:
    private_pem, _ = rsa_keys
    token = _token(private_pem, roles=("OPS",))
    response = secured_api.post(
        "/api/v1/ipam/plan/commit",
        json=_plan_body(),
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_planner_passes_guard_and_gets_404_for_unknown_intersection(
    secured_api: TestClient, rsa_keys: tuple[str, str]
) -> None:
    private_pem, _ = rsa_keys
    token = _token(private_pem, roles=("PLANNER",))
    response = secured_api.post(
        "/api/v1/ipam/plan/commit",
        json=_plan_body(),
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_only_ops_can_activate_subnet(secured_api: TestClient, rsa_keys: tuple[str, str]) -> None:
    private_pem, _ = rsa_keys
    viewer_token = _token(private_pem, roles=("VIEWER",))
    viewer_response = secured_api.post(
        f"/api/v1/subnets/{uuid.uuid4()}/activate",
        json={},
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert viewer_response.status_code == 403

    ops_token = _token(private_pem, roles=("OPS",))
    ops_response = secured_api.post(
        f"/api/v1/subnets/{uuid.uuid4()}/activate",
        json={},
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert ops_response.status_code == 404


def test_auth_disabled_allows_dev_user(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 200
    assert response.json()["username"] == "local-dev"


def test_production_forbids_disabling_auth() -> None:
    with pytest.raises(ValueError, match="AUTH_ENABLED"):
        Settings(app_env="production", auth_enabled=False)


def test_planner_commit_uses_token_identity_in_audit(
    secured_api: TestClient, db_session: Session, rsa_keys: tuple[str, str]
) -> None:
    domain = make_domain(db_session)
    pool = make_pool(db_session, domain, cidr="10.40.0.0/24", code="POOL-AUTH")
    intersection = make_intersection(db_session, "TJ-3001", "鉴权审计路口")
    private_pem, _ = rsa_keys
    token = _token(private_pem, roles=("PLANNER",), preferred_username="planner")

    response = secured_api.post(
        "/api/v1/ipam/plan/commit",
        json={
            "intersection_id": str(intersection.id),
            "network_domain_id": str(domain.id),
            "pool_id": str(pool.id),
            "device_count": 5,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200

    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.business_type == "subnet",
            AuditLog.business_id == response.json()["created"]["subnet_id"],
        )
    )
    assert audit is not None
    assert audit.operator_name == "planner"
    assert audit.operation_type == "CREATE"
