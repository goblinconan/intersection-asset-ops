"""当前用户接口：供 Web 与 Android 校验登录状态与角色。"""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core.security import UserContext

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", summary="获取当前登录用户")
def me(user: UserContext = Depends(get_current_user)) -> dict:
    return {
        "subject": user.subject,
        "username": user.username,
        "display_name": user.display_name,
        "email": user.email,
        "roles": sorted(user.roles),
        "expires_at": user.expires_at,
    }
