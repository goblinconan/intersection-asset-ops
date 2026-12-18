"""表单选项接口：登录后一次取齐字典与基础实体。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.services.catalog.options import options_payload

router = APIRouter(prefix="/options", tags=["options"])


@router.get("", summary="表单与筛选下拉选项")
def get_options(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return options_payload(db)
