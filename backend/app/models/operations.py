"""运营管理：导入任务、导入错误、审计日志、变更审批、系统参数、备份记录。"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class ImportJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Excel 导入任务：上传、预校验、提交三阶段的状态载体。"""

    __tablename__ = "import_jobs"
    __table_args__ = (
        CheckConstraint("mode IN ('CREATE','UPDATE','INCREMENTAL')", name="mode"),
        CheckConstraint(
            "status IN ('UPLOADED','VALIDATING','READY','COMMITTING','COMMITTED','FAILED','ROLLED_BACK')",
            name="status",
        ),
        CheckConstraint(
            "total_rows >= 0 AND valid_rows >= 0 AND warning_rows >= 0 AND error_rows >= 0", name="counters"
        ),
    )

    job_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default=text("0"))
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="CREATE", server_default="CREATE")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UPLOADED", server_default="UPLOADED"
    )
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    warning_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    sheet_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_report_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImportError(UUIDPrimaryKeyMixin, Base):
    """导入错误明细：逐行逐列记录，用于错误报告下载与页面定位。"""

    __tablename__ = "import_errors"
    __table_args__ = (
        CheckConstraint("severity IN ('ERROR','WARNING')", name="severity"),
        Index("ix_import_errors_job_id_row_number", "job_id", "row_number"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False
    )
    sheet_name: Mapped[str] = mapped_column(String(100), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    column_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    severity: Mapped[str] = mapped_column(String(10), nullable=False, default="ERROR", server_default="ERROR")
    error_code: Mapped[str] = mapped_column(String(50), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    raw_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuditLog(Base):
    """操作审计：只追加，业务变更与审计在同一事务内提交。"""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "operation_type IN ("
            "'CREATE','UPDATE','DELETE','EXPAND','IMPORT','EXPORT','APPROVE','LOGIN','LOGOUT',"
            "'TRANSITION','ASSIGN','RETURN'"
            ")",
            name="operation_type",
        ),
        Index("ix_audit_logs_created_at", text("created_at DESC")),
        Index("ix_audit_logs_business", "business_type", "business_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    operator_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    operator_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    operation_type: Mapped[str] = mapped_column(String(30), nullable=False)
    business_type: Mapped[str] = mapped_column(String(50), nullable=False)
    business_id: Mapped[str] = mapped_column(String(100), nullable=False)
    old_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    new_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    operation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_ip: Mapped[str | None] = mapped_column(INET, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ChangeRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """变更审批：IP 变更、Sub 扩容、VLAN 调整等高风险操作的双人审批载体。"""

    __tablename__ = "change_requests"
    __table_args__ = (
        CheckConstraint(
            "request_type IN ('IP_CHANGE','SUB_EXPANSION','VLAN_ADJUST','DEVICE_OFFLINE')",
            name="request_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT','PENDING','APPROVED','REJECTED','IMPLEMENTED','CANCELLED')", name="status"
        ),
    )

    request_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    request_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    before_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    after_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT", server_default="DRAFT")
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    applicant_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    applicant_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewer_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    implemented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    implementation_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class SystemConfig(Base):
    """系统参数：扩容系数、网关策略、VLAN 范围等可配置规则。"""

    __tablename__ = "system_configs"
    __table_args__ = (
        CheckConstraint("value_type IN ('STRING','INT','NUMBER','BOOL','JSON')", name="value_type"),
    )

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    value_type: Mapped[str] = mapped_column(String(20), nullable=False, default="JSON", server_default="JSON")
    group_name: Mapped[str] = mapped_column(
        String(50), nullable=False, default="general", server_default="general"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    editable: Mapped[bool] = mapped_column(nullable=False, default=True, server_default=text("true"))
    updated_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class BackupRecord(UUIDPrimaryKeyMixin, Base):
    """备份执行记录：全量/差异/WAL 归档/Excel 快照的执行结果。"""

    __tablename__ = "backup_records"
    __table_args__ = (
        CheckConstraint(
            "backup_type IN ('FULL','DIFF','INCR','WAL_ARCHIVE','EXCEL_SNAPSHOT','CONFIG')",
            name="backup_type",
        ),
        CheckConstraint("status IN ('RUNNING','SUCCESS','FAILED')", name="status"),
    )

    backup_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="RUNNING", server_default="RUNNING"
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    storage_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    triggered_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
