"""系统参数维护：按 value_type 校验取值，只读参数禁止在线修改。"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import SystemConfig
from app.services.catalog.common import iso
from app.services.ipam.audit import record as record_audit

VALUE_TYPE_LABELS = {
    "STRING": "字符串",
    "INT": "整数",
    "NUMBER": "数值",
    "BOOL": "布尔值",
    "JSON": "JSON",
}


def config_payload(config: SystemConfig) -> dict[str, Any]:
    return {
        "key": config.key,
        "value": config.value,
        "value_type": config.value_type,
        "group_name": config.group_name,
        "description": config.description,
        "editable": config.editable,
        "updated_by": config.updated_by,
        "updated_at": iso(config.updated_at),
    }


def list_configs(db: Session, *, group_name: str | None = None) -> list[dict[str, Any]]:
    query = select(SystemConfig).order_by(SystemConfig.group_name, SystemConfig.key)
    if group_name:
        query = query.where(SystemConfig.group_name == group_name)
    return [config_payload(item) for item in db.scalars(query).all()]


def _validate_value(config: SystemConfig, value: Any) -> Any:
    """按参数声明的类型校验取值，避免写入下游无法解析的值。"""
    value_type = config.value_type
    valid = {
        "STRING": isinstance(value, str),
        "INT": isinstance(value, int) and not isinstance(value, bool),
        "NUMBER": isinstance(value, int | float) and not isinstance(value, bool),
        "BOOL": isinstance(value, bool),
        "JSON": True,
    }.get(value_type, False)
    if not valid:
        raise ValidationAppError(
            f"参数 {config.key} 需要{VALUE_TYPE_LABELS.get(value_type, value_type)}类型的值",
            details={"key": config.key, "value_type": value_type, "value": value},
        )
    return value


def update_config(
    db: Session,
    key: str,
    value: Any,
    *,
    operator: str | None = None,
) -> dict[str, Any]:
    """更新单个系统参数，写入审计；参数为只读时拒绝。"""
    config = db.get(SystemConfig, key)
    if config is None:
        raise NotFoundError("系统参数不存在", details={"key": key})
    if not config.editable:
        raise ConflictError("该参数为只读，不允许在线修改", details={"key": key})
    _validate_value(config, value)

    old_value = config.value
    config.value = value
    config.updated_by = operator
    record_audit(
        db,
        operator=operator,
        operation_type="UPDATE",
        business_type="system_config",
        business_id=config.key,
        old_value={"value": old_value},
        new_value={"value": value},
        reason="维护系统参数",
    )
    db.flush()
    return config_payload(config)
