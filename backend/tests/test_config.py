import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_cors_origins_parsed_from_comma_string() -> None:
    settings = Settings(cors_origins="http://localhost:5173, http://127.0.0.1:5173")
    assert settings.cors_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_non_postgres_url_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///./test.db")


def test_issuer_defaults_to_base_url() -> None:
    settings = Settings(keycloak_base_url="http://127.0.0.1:18083/", keycloak_issuer_url=None)
    assert settings.keycloak_issuer == "http://127.0.0.1:18083/realms/intersection-asset-ops"
    assert settings.keycloak_jwks_url.startswith("http://127.0.0.1:18083/realms/")


def test_issuer_can_differ_from_jwks_source() -> None:
    # 生产：容器内取 JWKS 用内部地址，iss 校验用统一入口地址
    settings = Settings(
        keycloak_base_url="http://keycloak:8080",
        keycloak_issuer_url="http://localhost:8090/realms/intersection-asset-ops/",
    )
    assert settings.keycloak_issuer == "http://localhost:8090/realms/intersection-asset-ops"
    assert settings.keycloak_jwks_url == (
        "http://keycloak:8080/realms/intersection-asset-ops/protocol/openid-connect/certs"
    )
