"""分页参数与响应结构：列表接口统一返回 items/total/page/page_size/pages。"""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PageParams:
    """一次列表查询的分页参数，page 从 1 开始。"""

    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


@dataclass
class Page:
    """分页结果载体，as_dict() 直接作为接口响应。"""

    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "items": self.items,
            "total": self.total,
            "page": self.page,
            "page_size": self.page_size,
            "pages": (self.total + self.page_size - 1) // self.page_size,
        }
