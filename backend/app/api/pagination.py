"""列表接口通用分页依赖。"""

from fastapi import Query

from app.schemas.pagination import PageParams


def page_params(
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数，最大 100"),
) -> PageParams:
    return PageParams(page=page, page_size=page_size)
