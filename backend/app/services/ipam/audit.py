"""审计记录：与业务变更在同一事务内写入，保证可追溯。"""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def record(
    db: Session,
    *,
    operator: str | None,
    operation_type: str,
    business_type: str,
    business_id: str,
    new_value: dict[str, Any] | None = None,
    old_value: dict[str, Any] | None = None,
    reason: str | None = None,
) -> AuditLog:
    log = AuditLog(
        operator_name=operator,
        operation_type=operation_type,
        business_type=business_type,
        business_id=business_id,
        old_value=old_value,
        new_value=new_value,
        operation_reason=reason,
    )
    db.add(log)
    db.flush()
    return log
