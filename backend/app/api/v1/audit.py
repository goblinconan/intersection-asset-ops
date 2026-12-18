"""审计日志接口：按操作人、操作类型、业务对象与时间范围查询。"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, UserContext
from app.db import get_db
from app.schemas.pagination import PageParams
from app.services.operations.audit import list_audit_logs

router = APIRouter(prefix="/audit-logs", tags=["audit"])

OperationType = Literal[
    "CREATE", "UPDATE", "DELETE", "EXPAND", "IMPORT", "EXPORT", "APPROVE", "LOGIN", "LOGOUT"
]


@router.get("", summary="审计日志查询（分页）")
def list_api(
    operator: str | None = Query(default=None, max_length=100, description="操作人账号，模糊匹配"),
    operation_type: OperationType | None = Query(default=None),
    business_type: str | None = Query(default=None, max_length=50, description="如 subnet、device_ip"),
    business_id: str | None = Query(default=None, max_length=100, description="业务对象 ID"),
    started_at: datetime | None = Query(default=None, description="起始时间，含"),
    ended_at: datetime | None = Query(default=None, description="结束时间，含"),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    page = list_audit_logs(
        db,
        params=params,
        operator=operator,
        operation_type=operation_type,
        business_type=business_type,
        business_id=business_id,
        started_at=started_at,
        ended_at=ended_at,
    )
    return page.as_dict()
