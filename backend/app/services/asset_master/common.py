"""资产主数据服务层公共工具。"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError


def json_value(value: Any) -> Any:
    """把 Decimal/UUID/日期统一转为可序列化值。"""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value


def ensure_exists(db: Session, model: Any, entity_id: uuid.UUID | None, message: str, field: str) -> None:
    """校验引用对象存在，空值直接放行。"""
    if entity_id is None:
        return
    if db.get(model, entity_id) is None:
        raise NotFoundError(message, details={field: str(entity_id)})


def apply_patch(instance: Any, payload: Any, *, required: set[str], old_value: dict, new_value: dict) -> None:
    """按提交字段更新实例，记录前后值；required 中的字段禁止置空。"""
    from app.core.errors import ValidationAppError

    fields = payload.model_fields_set
    if not fields:
        raise ValidationAppError("未提供任何需要更新的字段")
    for name in fields:
        value = getattr(payload, name)
        if name in required and value is None:
            raise ValidationAppError(f"字段 {name} 不能为空", details={"field": name})
        old_value[name] = json_value(getattr(instance, name))
        setattr(instance, name, value)
        new_value[name] = json_value(value)
