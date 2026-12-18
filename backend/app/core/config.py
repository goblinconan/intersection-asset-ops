"""应用配置：从环境变量与 .env 读取，集中校验。"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/app/core/config.py -> 仓库根目录
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # 后者优先级更高：示例文件兜底缺省项，本地 .env 覆盖实际配置
        env_file=(PROJECT_ROOT / ".env.example", PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "IAOMP"
    app_env: str = "local"
    app_version: str = "1.0.0"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    # 环境变量以逗号分隔，禁用 pydantic-settings 的 JSON 预解析
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5174"])

    database_url: str = "postgresql+psycopg://iao:iao_dev_pwd@127.0.0.1:55434/asset_ops"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_timeout: int = 10
    db_echo: bool = False

    # ===== Keycloak / OIDC =====
    auth_enabled: bool = True
    keycloak_base_url: str = "http://127.0.0.1:18083"
    # 令牌 iss 的对外地址；生产环境 API 以容器内地址取 JWKS，而 iss 为统一入口地址
    keycloak_issuer_url: str | None = None
    keycloak_realm: str = "intersection-asset-ops"
    # Web 客户端 ID：资源角色也按该客户端读取
    keycloak_client_id: str = "iao-web"
    # 访问令牌必须包含的 audience，由 realm 中的 audience mapper 写入
    keycloak_audience: str = "iao-api"
    keycloak_leeway_seconds: int = 30
    keycloak_jwks_timeout: float = 5.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("keycloak_base_url")
    @classmethod
    def strip_base_url(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("keycloak_issuer_url")
    @classmethod
    def strip_issuer_url(cls, value: str | None) -> str | None:
        return value.rstrip("/") if value else None

    @model_validator(mode="after")
    def guard_auth_enabled(self) -> "Settings":
        # 认证只能在本地/测试环境关闭，避免误配置导致生产裸奔
        if not self.auth_enabled and self.app_env not in {"local", "test", "dev"}:
            raise ValueError("非本地环境禁止关闭 AUTH_ENABLED")
        return self

    @property
    def keycloak_issuer(self) -> str:
        if self.keycloak_issuer_url:
            return self.keycloak_issuer_url
        return f"{self.keycloak_base_url}/realms/{self.keycloak_realm}"

    @property
    def keycloak_jwks_url(self) -> str:
        # JWKS 始终从 base_url 获取；iss 可能被配置为对外地址
        return (
            f"{self.keycloak_base_url}/realms/{self.keycloak_realm}"
            "/protocol/openid-connect/certs"
        )

    @field_validator("database_url")
    @classmethod
    def require_postgres(cls, value: str) -> str:
        if not value.startswith("postgresql"):
            raise ValueError("DATABASE_URL 必须是 PostgreSQL 连接串")
        return value

    @property
    def is_local(self) -> bool:
        return self.app_env in {"local", "test", "dev"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
