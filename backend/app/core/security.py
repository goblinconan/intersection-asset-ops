"""Keycloak OIDC 访问令牌校验与角色映射。

安全约定：
- 只接受 RS256 签名，强制校验 iss / aud / exp / sub；
- 角色来自 realm_access.roles 与 resource_access[client_id].roles，仅保留本系统六种角色；
- 任何校验失败统一抛出 401，不向调用方泄露具体失败细节。
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient

from app.core.config import settings
from app.core.errors import UnauthorizedError

SUPER_ADMIN = "SUPER_ADMIN"
SYSTEM_ADMIN = "SYSTEM_ADMIN"
PLANNER = "PLANNER"
OPS = "OPS"
APPROVER = "APPROVER"
VIEWER = "VIEWER"

ALL_ROLES = frozenset({SUPER_ADMIN, SYSTEM_ADMIN, PLANNER, OPS, APPROVER, VIEWER})
# 规划类写操作：主地址段提交、Sub 扩容
PLANNING_ROLES = (SUPER_ADMIN, SYSTEM_ADMIN, PLANNER)
# 运维类写操作：网络实施确认
OPERATION_ROLES = (SUPER_ADMIN, SYSTEM_ADMIN, OPS)
# 审批类操作（B8 变更审批使用）
APPROVAL_ROLES = (SUPER_ADMIN, APPROVER)
# 变更申请：规划与运维角色均可发起，审批与实施分别由 APPROVAL_ROLES/OPERATION_ROLES 承担
CHANGE_REQUEST_ROLES = (SUPER_ADMIN, SYSTEM_ADMIN, PLANNER, OPS)


@dataclass(frozen=True)
class UserContext:
    """一次请求的登录用户上下文，来自已校验的访问令牌。"""

    subject: str
    username: str
    display_name: str
    email: str | None
    roles: frozenset[str]
    expires_at: int

    def has_any_role(self, *roles: str) -> bool:
        return bool(self.roles.intersection(roles))


DEV_USER = UserContext(
    subject="local-dev",
    username="local-dev",
    display_name="本地开发用户",
    email=None,
    roles=ALL_ROLES,
    expires_at=0,
)


def extract_roles(claims: Mapping[str, Any], client_id: str) -> frozenset[str]:
    """合并 realm 与客户端角色，过滤未知角色并统一大写。"""
    roles: set[str] = set()
    containers: list[Any] = [claims.get("realm_access")]
    resource_access = claims.get("resource_access")
    if isinstance(resource_access, Mapping):
        containers.append(resource_access.get(client_id))
    for container in containers:
        if not isinstance(container, Mapping):
            continue
        values = container.get("roles")
        if isinstance(values, Iterable) and not isinstance(values, str | bytes):
            roles.update(str(value).upper() for value in values)
    return frozenset(roles & ALL_ROLES)


def decode_access_token(
    token: str,
    *,
    key: Any,
    issuer: str,
    audience: str,
    client_id: str,
    leeway: int = 30,
) -> UserContext:
    """校验签名与标准声明，返回登录用户上下文。"""
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=audience,
            issuer=issuer,
            leeway=leeway,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError(
            "访问令牌无效或已过期，请重新登录",
            details={"reason": exc.__class__.__name__},
            headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
        ) from exc

    username = str(claims.get("preferred_username") or claims.get("azp") or claims["sub"])
    full_name = claims.get("name") or " ".join(
        part for part in (claims.get("given_name"), claims.get("family_name")) if part
    )
    email = claims.get("email")
    return UserContext(
        subject=str(claims["sub"]),
        username=username,
        display_name=full_name or username,
        email=str(email) if email else None,
        roles=extract_roles(claims, client_id),
        expires_at=int(claims["exp"]),
    )


class TokenVerifier:
    """基于 Keycloak JWKS 的访问令牌校验器；测试可注入静态公钥。"""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        client_id: str,
        jwks_url: str,
        leeway: int = 30,
        timeout: float = 5.0,
        signing_key: Any | None = None,
    ) -> None:
        self.issuer = issuer
        self.audience = audience
        self.client_id = client_id
        self.leeway = leeway
        self._signing_key = signing_key
        self._jwks_client = (
            None
            if signing_key is not None
            else PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=timeout)
        )

    def _resolve_key(self, token: str) -> Any:
        if self._signing_key is not None:
            return self._signing_key
        try:
            return self._jwks_client.get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientError as exc:
            raise UnauthorizedError(
                "无法获取令牌签名密钥，请稍后重试",
                details={"reason": exc.__class__.__name__},
                headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
            ) from exc

    def verify(self, token: str) -> UserContext:
        return decode_access_token(
            token,
            key=self._resolve_key(token),
            issuer=self.issuer,
            audience=self.audience,
            client_id=self.client_id,
            leeway=self.leeway,
        )


@lru_cache
def get_token_verifier() -> TokenVerifier:
    return TokenVerifier(
        issuer=settings.keycloak_issuer,
        audience=settings.keycloak_audience,
        client_id=settings.keycloak_client_id,
        jwks_url=settings.keycloak_jwks_url,
        leeway=settings.keycloak_leeway_seconds,
        timeout=settings.keycloak_jwks_timeout,
    )
