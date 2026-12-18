"""备份执行记录查询：全量、差异、WAL 归档与 Excel 快照的执行结果。"""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import BackupRecord
from app.schemas.pagination import Page, PageParams
from app.services.catalog.common import iso


def backup_payload(record: BackupRecord) -> dict[str, Any]:
    return {
        "id": str(record.id),
        "backup_type": record.backup_type,
        "status": record.status,
        "started_at": iso(record.started_at),
        "finished_at": iso(record.finished_at),
        "size_bytes": record.size_bytes,
        "storage_path": record.storage_path,
        "checksum": record.checksum,
        "retention_until": iso(record.retention_until),
        "message": record.message,
        "triggered_by": record.triggered_by,
    }


def list_backups(
    db: Session,
    *,
    params: PageParams,
    backup_type: str | None = None,
    status: str | None = None,
) -> Page:
    filters = []
    if backup_type:
        filters.append(BackupRecord.backup_type == backup_type)
    if status:
        filters.append(BackupRecord.status == status)

    total = db.scalar(select(func.count(BackupRecord.id)).where(*filters)) or 0
    records = db.scalars(
        select(BackupRecord)
        .where(*filters)
        .order_by(BackupRecord.started_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[backup_payload(record) for record in records],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def get_backup(db: Session, backup_id: uuid.UUID) -> dict[str, Any]:
    record = db.get(BackupRecord, backup_id)
    if record is None:
        raise NotFoundError("备份记录不存在", details={"backup_id": str(backup_id)})
    return backup_payload(record)
