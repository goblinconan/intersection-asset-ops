"""全局搜索接口与平台概览。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import UserContext
from app.db import get_db
from app.services.catalog.dashboard import summary as dashboard_summary
from app.services.catalog.search import global_search

search_router = APIRouter(prefix="/search", tags=["search"])
dashboard_router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@search_router.get("", summary="全局搜索：路口、地址段、设备与 IP")
def search_api(
    q: str = Query(min_length=1, max_length=100, description="关键字：编码、名称、CIDR 或 IP"),
    limit: int = Query(default=10, ge=1, le=50, description="每组返回条数"),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return global_search(db, query=q, limit=limit)


@dashboard_router.get("/summary", summary="平台概览统计")
def dashboard_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return dashboard_summary(db)
