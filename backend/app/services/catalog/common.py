"""查询服务公共工具：时间与地址类型的安全序列化。"""

from datetime import date, datetime
from typing import Any


def text(value: Any) -> str | None:
    """把 CIDR/INET 等数据库类型统一转为字符串，空值保持 None。"""
    return None if value is None else str(value)


def iso(value: datetime | date | None) -> str | None:
    return None if value is None else value.isoformat()


def _escape(keyword: str) -> str:
    return keyword.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def like(keyword: str) -> str:
    """构造模糊匹配模式，转义用户输入中的通配符。"""
    return f"%{_escape(keyword)}%"


def prefix_like(keyword: str) -> str:
    """构造前缀匹配模式，用于 IP 地址联想。"""
    return f"{_escape(keyword)}%"
