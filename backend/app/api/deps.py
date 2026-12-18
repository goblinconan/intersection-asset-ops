"""鉴权依赖：Bearer 访问令牌校验与角色守卫。"""

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import DEV_USER, TokenVerifier, UserContext, get_token_verifier

bearer_scheme = HTTPBearer(auto_error=False, description="Keycloak 访问令牌（Bearer）")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> UserContext:
    """解析并校验访问令牌；本地/测试环境可通过 AUTH_ENABLED=false 跳过。"""
    if not settings.auth_enabled:
        return DEV_USER
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError(
            "缺少访问令牌，请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verifier.verify(credentials.credentials)


def require_roles(*roles: str) -> Callable[..., UserContext]:
    """生成角色守卫依赖：命中任一角色即放行，否则 403。"""

    def dependency(user: UserContext = Depends(get_current_user)) -> UserContext:
        if not user.has_any_role(*roles):
            raise ForbiddenError(
                "当前账号无权执行该操作",
                details={"required_roles": list(roles), "current_roles": sorted(user.roles)},
            )
        return user

    return dependency
