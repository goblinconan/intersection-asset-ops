"""Excel 批量导入：解析、逐行校验、错误报告与原子提交。"""

import csv
import io
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.models import (
    Device,
    DeviceType,
    ImportError,
    ImportJob,
    Intersection,
    Region,
    SystemConfig,
)
from app.schemas.pagination import Page, PageParams
from app.services.catalog.common import iso
from app.services.imports.template import (
    DEVICE_HEADERS,
    DEVICE_SHEET,
    INTERSECTION_HEADERS,
    INTERSECTION_SHEET,
)
from app.services.ipam.audit import record as record_audit

logger = logging.getLogger(__name__)

MODES = ("CREATE", "UPDATE", "INCREMENTAL")
INTERSECTION_STATUSES = {"PLANNING", "ACTIVE", "SUSPENDED", "DISABLED"}
DEVICE_STATUSES = {"PLANNED", "ONLINE", "OFFLINE", "FAULT", "RETIRED"}
CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
MAC_PATTERN = re.compile(r"^[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}$")

MAX_FILE_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_ROWS = 20000
ERROR_PREVIEW_LIMIT = 200

# 校验结果中的行数据存放在 sheet_summary["_rows"]，对外响应会剔除该内部键
ROWS_KEY = "_rows"


@dataclass
class RowIssue:
    sheet_name: str
    row_number: int
    severity: str
    error_code: str
    message: str
    column_name: str | None = None
    raw_value: str | None = None


@dataclass
class RowRecord:
    sheet_name: str
    row_number: int
    raw: dict[str, Any]
    data: dict[str, Any] = field(default_factory=dict)
    action: str = "CREATE"
    error_count: int = 0
    warning_count: int = 0

    @property
    def valid(self) -> bool:
        return self.error_count == 0


@dataclass
class ValidationResult:
    issues: list[RowIssue]
    intersections: list[dict[str, Any]]
    devices: list[dict[str, Any]]
    summary: dict[str, Any]
    total_rows: int
    valid_rows: int
    warning_rows: int
    error_rows: int
    ready: bool


def _now() -> datetime:
    return datetime.now(UTC)


def _text(value: Any) -> str | None:
    """单元格取值：去空白，数字转文本，空值返回 None。"""
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip() or None


def _issue(
    record: RowRecord,
    issues: list[RowIssue],
    severity: str,
    error_code: str,
    message: str,
    *,
    column: str | None = None,
    raw: Any = None,
) -> None:
    issues.append(
        RowIssue(
            sheet_name=record.sheet_name,
            row_number=record.row_number,
            severity=severity,
            error_code=error_code,
            message=message,
            column_name=column,
            raw_value=_text(raw),
        )
    )
    if severity == "ERROR":
        record.error_count += 1
    else:
        record.warning_count += 1


def _read_rows(
    workbook: Any,
    sheet_name: str,
    headers: list[str],
    issues: list[RowIssue],
) -> list[tuple[int, dict[str, Any]]]:
    if sheet_name not in workbook.sheetnames:
        issues.append(
            RowIssue(
                sheet_name=sheet_name,
                row_number=0,
                severity="ERROR",
                error_code="SHEET_MISSING",
                message=f"缺少工作表「{sheet_name}」，请使用导入模板填写",
            )
        )
        return []

    sheet = workbook[sheet_name]
    header_row = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), ())
    positions: dict[str, int] = {}
    for index, value in enumerate(header_row):
        name = _text(value)
        if name and name not in positions:
            positions[name] = index

    missing = [name for name in headers if name not in positions]
    if missing:
        issues.append(
            RowIssue(
                sheet_name=sheet_name,
                row_number=1,
                severity="ERROR",
                error_code="SHEET_HEADER_MISSING",
                message=f"表头缺少列：{'、'.join(missing)}，请使用导入模板填写",
                column_name="、".join(missing),
            )
        )
        return []

    rows: list[tuple[int, dict[str, Any]]] = []
    for row_number, values in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        raw = {name: values[positions[name]] if positions[name] < len(values) else None for name in headers}
        if all(_text(value) is None for value in raw.values()):
            continue
        rows.append((row_number, raw))
    return rows


def _coordinate(
    record: RowRecord,
    issues: list[RowIssue],
    value: Any,
    label: str,
    limit: int,
) -> str | None:
    text = _text(value)
    if text is None:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        _issue(record, issues, "ERROR", "INVALID_COORDINATE", f"{label}必须是数字", column=label, raw=text)
        return None
    if not Decimal(-limit) <= number <= Decimal(limit):
        _issue(
            record,
            issues,
            "ERROR",
            "INVALID_COORDINATE",
            f"{label}必须在 -{limit} 到 {limit} 之间",
            column=label,
            raw=text,
        )
        return None
    return str(number.quantize(Decimal("0.000001")))


def _validate_code(
    record: RowRecord,
    issues: list[RowIssue],
    code: str | None,
    *,
    label: str,
    column: str,
    min_length: int,
    max_length: int,
) -> None:
    if code is None:
        _issue(record, issues, "ERROR", "CODE_REQUIRED", f"{label}不能为空", column=column)
        return
    if not min_length <= len(code) <= max_length or not CODE_PATTERN.match(code):
        _issue(
            record,
            issues,
            "ERROR",
            "INVALID_CODE",
            f"{label}需为 {min_length}-{max_length} 位字母、数字、下划线或短横线",
            column=column,
            raw=code,
        )


def _max_rows(db: Session) -> int:
    config = db.get(SystemConfig, "import.max_rows")
    value = config.value if config is not None else None
    if isinstance(value, (int, float)) and value > 0:
        return int(value)
    return DEFAULT_MAX_ROWS


def _sheet_summary(records: list[RowRecord], sheet_name: str) -> dict[str, Any]:
    return {
        "sheet": sheet_name,
        "rows": len(records),
        "valid": sum(1 for record in records if record.valid),
        "create": sum(1 for record in records if record.valid and record.action == "CREATE"),
        "update": sum(1 for record in records if record.valid and record.action == "UPDATE"),
        "errors": sum(1 for record in records if not record.valid),
        "warnings": sum(1 for record in records if record.warning_count),
    }


def validate_workbook(db: Session, content: bytes, *, mode: str, max_rows: int) -> ValidationResult:
    """解析工作簿并逐行校验，返回问题明细、可提交行与统计结果。"""
    try:
        workbook = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:  # 边界：损坏或非 xlsx 文件
        raise ValidationAppError("无法解析 Excel 文件，请确认是 .xlsx 格式并使用导入模板填写") from exc

    issues: list[RowIssue] = []
    try:
        intersection_raw = _read_rows(workbook, INTERSECTION_SHEET, INTERSECTION_HEADERS, issues)
        device_raw = _read_rows(workbook, DEVICE_SHEET, DEVICE_HEADERS, issues)
    finally:
        workbook.close()

    total_rows = len(intersection_raw) + len(device_raw)
    if total_rows == 0:
        issues.append(
            RowIssue(
                sheet_name="",
                row_number=0,
                severity="ERROR",
                error_code="EMPTY_FILE",
                message="未发现可导入的数据行，请填写路口或设备数据后重新上传",
            )
        )
    if total_rows > max_rows:
        raise ValidationAppError(
            f"单次导入不得超过 {max_rows} 行，请拆分文件后重新上传",
            details={"max_rows": max_rows, "total_rows": total_rows},
        )

    region_map = {region.code: region for region in db.scalars(select(Region))}
    type_map = {device_type.code: device_type for device_type in db.scalars(select(DeviceType))}

    codes = {_text(raw["路口编码"]) for _, raw in intersection_raw}
    codes |= {_text(raw["路口编码"]) for _, raw in device_raw}
    codes.discard(None)
    existing_intersections = (
        {item.code: item for item in db.scalars(select(Intersection).where(Intersection.code.in_(codes)))}
        if codes
        else {}
    )

    intersection_records: list[RowRecord] = []
    by_intersection_code: dict[str, RowRecord] = {}

    for row_number, raw in intersection_raw:
        record = RowRecord(INTERSECTION_SHEET, row_number, raw)
        code = _text(raw["路口编码"])
        name = _text(raw["路口名称"])
        region_code = _text(raw["所属区域编码"])
        status = _text(raw["状态"])
        description = _text(raw["描述"])

        _validate_code(
            record,
            issues,
            code,
            label="路口编码",
            column="路口编码",
            min_length=2,
            max_length=50,
        )
        if name is None:
            _issue(record, issues, "ERROR", "NAME_REQUIRED", "路口名称不能为空", column="路口名称")
        elif not 2 <= len(name) <= 200:
            _issue(
                record,
                issues,
                "ERROR",
                "INVALID_NAME",
                "路口名称长度需为 2-200 个字符",
                column="路口名称",
                raw=name,
            )

        if code and code in by_intersection_code:
            first = by_intersection_code[code]
            _issue(
                record,
                issues,
                "ERROR",
                "DUPLICATE_IN_FILE",
                f"路口编码 {code} 在文件中重复（首次出现于第 {first.row_number} 行）",
                column="路口编码",
                raw=code,
            )
        elif code:
            by_intersection_code[code] = record

        existing = existing_intersections.get(code) if code else None
        if existing is not None:
            record.action = "UPDATE"
            if mode == "CREATE":
                _issue(
                    record,
                    issues,
                    "ERROR",
                    "INTERSECTION_EXISTS",
                    f"路口编码 {code} 已存在，CREATE 模式不允许覆盖",
                    column="路口编码",
                    raw=code,
                )
        elif mode == "UPDATE":
            _issue(
                record,
                issues,
                "ERROR",
                "INTERSECTION_NOT_FOUND",
                f"路口编码 {code or ''} 不存在，UPDATE 模式仅更新已有路口",
                column="路口编码",
                raw=code,
            )

        if region_code and region_code not in region_map:
            _issue(
                record,
                issues,
                "ERROR",
                "UNKNOWN_REGION",
                f"所属区域编码 {region_code} 不在区域字典中",
                column="所属区域编码",
                raw=region_code,
            )

        if status is None:
            status = "PLANNING"
        elif status not in INTERSECTION_STATUSES:
            _issue(
                record,
                issues,
                "ERROR",
                "INVALID_STATUS",
                f"路口状态 {status} 不合法，可选值：{'、'.join(sorted(INTERSECTION_STATUSES))}",
                column="状态",
                raw=status,
            )

        if description and len(description) > 500:
            _issue(
                record,
                issues,
                "ERROR",
                "FIELD_TOO_LONG",
                "描述不能超过 500 个字符",
                column="描述",
                raw=description,
            )

        record.data = {
            "row_number": row_number,
            "code": code,
            "name": name,
            "region_code": region_code,
            "longitude": _coordinate(record, issues, raw["经度"], "经度", 180),
            "latitude": _coordinate(record, issues, raw["纬度"], "纬度", 90),
            "status": status,
            "description": description,
            "action": record.action,
        }
        intersection_records.append(record)

    device_records: list[RowRecord] = []
    seen_devices: dict[tuple[str, str], RowRecord] = {}

    device_codes = {_text(raw["设备编号"]) for _, raw in device_raw}
    device_codes.discard(None)
    existing_devices: dict[tuple[uuid.UUID, str], Device] = {}
    if existing_intersections and device_codes:
        rows = db.scalars(
            select(Device).where(
                Device.intersection_id.in_([item.id for item in existing_intersections.values()]),
                Device.device_code.in_(device_codes),
            )
        )
        existing_devices = {(device.intersection_id, device.device_code): device for device in rows}

    for row_number, raw in device_raw:
        record = RowRecord(DEVICE_SHEET, row_number, raw)
        intersection_code = _text(raw["路口编码"])
        device_code = _text(raw["设备编号"])
        device_name = _text(raw["设备名称"])
        type_code = _text(raw["设备类型编码"])
        manufacturer = _text(raw["厂商"])
        model = _text(raw["型号"])
        serial_number = _text(raw["序列号"])
        mac_address = _text(raw["MAC地址"])
        status = _text(raw["状态"])
        description = _text(raw["描述"])

        file_record = by_intersection_code.get(intersection_code) if intersection_code else None
        existing_intersection = existing_intersections.get(intersection_code) if intersection_code else None

        if intersection_code is None:
            _issue(record, issues, "ERROR", "INTERSECTION_REQUIRED", "路口编码不能为空", column="路口编码")
        elif file_record is not None:
            if not file_record.valid:
                _issue(
                    record,
                    issues,
                    "ERROR",
                    "INTERSECTION_ROW_INVALID",
                    f"路口 {intersection_code} 的导入行存在错误，请先修正路口表",
                    column="路口编码",
                    raw=intersection_code,
                )
            elif file_record.action == "CREATE":
                _issue(
                    record,
                    issues,
                    "WARNING",
                    "INTERSECTION_CREATED_IN_BATCH",
                    f"路口 {intersection_code} 将由本批次创建，设备随后写入",
                    column="路口编码",
                    raw=intersection_code,
                )
        elif existing_intersection is None:
            _issue(
                record,
                issues,
                "ERROR",
                "UNKNOWN_INTERSECTION",
                f"路口编码 {intersection_code} 不存在",
                column="路口编码",
                raw=intersection_code,
            )

        _validate_code(
            record,
            issues,
            device_code,
            label="设备编号",
            column="设备编号",
            min_length=2,
            max_length=100,
        )
        if device_name is None:
            _issue(record, issues, "ERROR", "NAME_REQUIRED", "设备名称不能为空", column="设备名称")
        elif not 2 <= len(device_name) <= 200:
            _issue(
                record,
                issues,
                "ERROR",
                "INVALID_NAME",
                "设备名称长度需为 2-200 个字符",
                column="设备名称",
                raw=device_name,
            )

        if type_code is None:
            _issue(
                record,
                issues,
                "ERROR",
                "DEVICE_TYPE_REQUIRED",
                "设备类型编码不能为空",
                column="设备类型编码",
            )
        elif type_code not in type_map:
            _issue(
                record,
                issues,
                "ERROR",
                "UNKNOWN_DEVICE_TYPE",
                f"设备类型编码 {type_code} 不在设备类型字典中",
                column="设备类型编码",
                raw=type_code,
            )

        if mac_address:
            if not MAC_PATTERN.match(mac_address):
                _issue(
                    record,
                    issues,
                    "ERROR",
                    "INVALID_MAC",
                    "MAC 地址格式应为 AA:BB:CC:DD:EE:FF 或 AA-BB-CC-DD-EE-FF",
                    column="MAC地址",
                    raw=mac_address,
                )
                mac_address = None
            else:
                mac_address = mac_address.upper().replace("-", ":")

        if status is None:
            status = "PLANNED"
        elif status not in DEVICE_STATUSES:
            _issue(
                record,
                issues,
                "ERROR",
                "INVALID_STATUS",
                f"设备状态 {status} 不合法，可选值：{'、'.join(sorted(DEVICE_STATUSES))}",
                column="状态",
                raw=status,
            )

        for column, value in (
            ("厂商", manufacturer),
            ("型号", model),
            ("序列号", serial_number),
        ):
            if value and len(value) > 100:
                _issue(
                    record,
                    issues,
                    "ERROR",
                    "FIELD_TOO_LONG",
                    f"{column}不能超过 100 个字符",
                    column=column,
                    raw=value,
                )
        if description and len(description) > 500:
            _issue(
                record,
                issues,
                "ERROR",
                "FIELD_TOO_LONG",
                "描述不能超过 500 个字符",
                column="描述",
                raw=description,
            )

        if intersection_code and device_code:
            key = (intersection_code, device_code)
            if key in seen_devices:
                first = seen_devices[key]
                _issue(
                    record,
                    issues,
                    "ERROR",
                    "DUPLICATE_IN_FILE",
                    f"设备编号 {device_code} 在路口 {intersection_code} 内重复"
                    f"（首次出现于第 {first.row_number} 行）",
                    column="设备编号",
                    raw=device_code,
                )
            else:
                seen_devices[key] = record

        existing_device = (
            existing_devices.get((existing_intersection.id, device_code))
            if existing_intersection is not None and device_code
            else None
        )
        if existing_device is not None:
            record.action = "UPDATE"
            if mode == "CREATE":
                _issue(
                    record,
                    issues,
                    "ERROR",
                    "DEVICE_EXISTS",
                    f"设备 {intersection_code}/{device_code} 已存在，CREATE 模式不允许覆盖",
                    column="设备编号",
                    raw=device_code,
                )
        elif mode == "UPDATE" and existing_intersection is not None and device_code:
            _issue(
                record,
                issues,
                "ERROR",
                "DEVICE_NOT_FOUND",
                f"设备 {intersection_code}/{device_code} 不存在，UPDATE 模式仅更新已有设备",
                column="设备编号",
                raw=device_code,
            )

        record.data = {
            "row_number": row_number,
            "intersection_code": intersection_code,
            "device_code": device_code,
            "device_name": device_name,
            "device_type_code": type_code,
            "manufacturer": manufacturer,
            "model": model,
            "serial_number": serial_number,
            "mac_address": mac_address,
            "status": status,
            "description": description,
            "action": record.action,
        }
        device_records.append(record)

    all_records = [*intersection_records, *device_records]
    valid_records = [record for record in all_records if record.valid]
    error_rows = sum(1 for record in all_records if not record.valid)
    warning_rows = sum(1 for record in all_records if record.warning_count and record.valid)
    has_error_issue = any(issue.severity == "ERROR" for issue in issues)
    ready = bool(valid_records) and not has_error_issue

    summary = {
        "intersections": _sheet_summary(intersection_records, INTERSECTION_SHEET),
        "devices": _sheet_summary(device_records, DEVICE_SHEET),
        ROWS_KEY: {
            "intersections": [record.data for record in intersection_records if record.valid],
            "devices": [record.data for record in device_records if record.valid],
        },
    }
    return ValidationResult(
        issues=issues,
        intersections=summary[ROWS_KEY]["intersections"],
        devices=summary[ROWS_KEY]["devices"],
        summary=summary,
        total_rows=total_rows,
        valid_rows=len(valid_records),
        warning_rows=warning_rows,
        error_rows=error_rows,
        ready=ready,
    )


def _job_no() -> str:
    return f"IMP-{datetime.now(UTC):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6].upper()}"


def create_import_job(
    db: Session,
    *,
    file_name: str,
    content: bytes,
    mode: str,
    operator: str | None,
) -> ImportJob:
    """创建任务并同步完成预校验，校验结果与可提交行随任务一起落库。"""
    if mode not in MODES:
        raise ValidationAppError("导入模式不合法", details={"mode": mode, "allowed": list(MODES)})

    job = ImportJob(
        job_no=_job_no(),
        file_name=file_name[:255],
        file_size=len(content),
        mode=mode,
        status="UPLOADED",
        created_by=operator,
        started_at=_now(),
    )
    db.add(job)
    db.flush()

    job.status = "VALIDATING"
    result = validate_workbook(db, content, mode=mode, max_rows=_max_rows(db))

    job.total_rows = result.total_rows
    job.valid_rows = result.valid_rows
    job.warning_rows = result.warning_rows
    job.error_rows = result.error_rows
    job.sheet_summary = result.summary
    job.status = "READY" if result.ready else "FAILED"
    job.finished_at = _now()
    job.message = (
        f"校验通过，可提交 {result.valid_rows} 行"
        if result.ready
        else f"校验未通过：{result.error_rows} 行数据存在错误，请查看错误明细并修正后重新上传"
    )

    for issue in result.issues:
        db.add(
            ImportError(
                job_id=job.id,
                sheet_name=issue.sheet_name or "-",
                row_number=issue.row_number,
                column_name=issue.column_name,
                severity=issue.severity,
                error_code=issue.error_code,
                message=issue.message,
                raw_value=issue.raw_value,
            )
        )
    db.flush()
    return job


def get_job(db: Session, job_id: uuid.UUID) -> ImportJob:
    job = db.get(ImportJob, job_id)
    if job is None:
        raise NotFoundError("导入任务不存在", details={"job_id": str(job_id)})
    return job


def _error_payload(item: ImportError) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "sheet_name": item.sheet_name,
        "row_number": item.row_number,
        "column_name": item.column_name,
        "severity": item.severity,
        "error_code": item.error_code,
        "message": item.message,
        "raw_value": item.raw_value,
    }


def _sections(summary: dict[str, Any] | None) -> dict[str, Any]:
    if not summary:
        return {}
    return {key: value for key, value in summary.items() if not key.startswith("_")}


def job_payload(
    job: ImportJob,
    *,
    errors: list[ImportError] | None = None,
    error_total: int | None = None,
) -> dict[str, Any]:
    payload = {
        "id": str(job.id),
        "job_no": job.job_no,
        "file_name": job.file_name,
        "file_size": job.file_size,
        "mode": job.mode,
        "status": job.status,
        "total_rows": job.total_rows,
        "valid_rows": job.valid_rows,
        "warning_rows": job.warning_rows,
        "error_rows": job.error_rows,
        "sections": _sections(job.sheet_summary),
        "message": job.message,
        "created_by": job.created_by,
        "started_at": iso(job.started_at),
        "finished_at": iso(job.finished_at),
        "created_at": iso(job.created_at),
        "updated_at": iso(job.updated_at),
        "can_commit": job.status == "READY",
        "error_total": error_total if error_total is not None else 0,
        "errors": [_error_payload(item) for item in errors or []],
    }
    return payload


def detail_payload(db: Session, job: ImportJob) -> dict[str, Any]:
    error_total = db.scalar(select(func.count(ImportError.id)).where(ImportError.job_id == job.id)) or 0
    errors = db.scalars(
        select(ImportError)
        .where(ImportError.job_id == job.id)
        .order_by(ImportError.sheet_name, ImportError.row_number, ImportError.id)
        .limit(ERROR_PREVIEW_LIMIT)
    ).all()
    return job_payload(job, errors=list(errors), error_total=error_total)


def list_jobs(db: Session, *, params: PageParams) -> Page:
    total = db.scalar(select(func.count(ImportJob.id))) or 0
    rows = db.execute(
        select(
            ImportJob.id,
            ImportJob.job_no,
            ImportJob.file_name,
            ImportJob.file_size,
            ImportJob.mode,
            ImportJob.status,
            ImportJob.total_rows,
            ImportJob.valid_rows,
            ImportJob.warning_rows,
            ImportJob.error_rows,
            ImportJob.message,
            ImportJob.created_by,
            ImportJob.finished_at,
            ImportJob.created_at,
        )
        .order_by(ImportJob.created_at.desc(), ImportJob.job_no.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    items = [
        {
            "id": str(row.id),
            "job_no": row.job_no,
            "file_name": row.file_name,
            "file_size": row.file_size,
            "mode": row.mode,
            "status": row.status,
            "total_rows": row.total_rows,
            "valid_rows": row.valid_rows,
            "warning_rows": row.warning_rows,
            "error_rows": row.error_rows,
            "message": row.message,
            "created_by": row.created_by,
            "finished_at": iso(row.finished_at),
            "created_at": iso(row.created_at),
            "can_commit": row.status == "READY",
        }
        for row in rows
    ]
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def list_errors(db: Session, job_id: uuid.UUID, *, params: PageParams) -> Page:
    job = get_job(db, job_id)
    total = db.scalar(select(func.count(ImportError.id)).where(ImportError.job_id == job.id)) or 0
    items = db.scalars(
        select(ImportError)
        .where(ImportError.job_id == job.id)
        .order_by(ImportError.sheet_name, ImportError.row_number, ImportError.id)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return Page(
        items=[_error_payload(item) for item in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def error_report_csv(db: Session, job: ImportJob) -> str:
    """生成带 BOM 的错误报告 CSV，便于 Excel 直接打开中文。"""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(["工作表", "行号", "列名", "级别", "错误码", "错误说明", "原始值"])
    items = db.scalars(
        select(ImportError)
        .where(ImportError.job_id == job.id)
        .order_by(ImportError.sheet_name, ImportError.row_number, ImportError.id)
    )
    for item in items:
        writer.writerow(
            [
                item.sheet_name,
                item.row_number,
                item.column_name or "",
                item.severity,
                item.error_code,
                item.message,
                item.raw_value or "",
            ]
        )
    return buffer.getvalue()


def _apply_rows(db: Session, rows: dict[str, Any]) -> dict[str, int]:
    intersection_rows = rows.get("intersections") or []
    device_rows = rows.get("devices") or []

    region_map = {region.code: region for region in db.scalars(select(Region))}
    type_map = {device_type.code: device_type for device_type in db.scalars(select(DeviceType))}

    codes = {row["code"] for row in intersection_rows}
    codes |= {row["intersection_code"] for row in device_rows}
    codes.discard(None)
    existing = (
        {item.code: item for item in db.scalars(select(Intersection).where(Intersection.code.in_(codes)))}
        if codes
        else {}
    )
    intersection_map: dict[str, Intersection] = dict(existing)

    created = updated = 0
    for row in intersection_rows:
        region_code = row.get("region_code")
        region = region_map.get(region_code) if region_code else None
        if region_code and region is None:
            raise ConflictError(f"区域 {region_code} 已不存在，请重新上传校验")
        values = {
            "name": row["name"],
            "region_id": region.id if region else None,
            "longitude": Decimal(row["longitude"]) if row.get("longitude") is not None else None,
            "latitude": Decimal(row["latitude"]) if row.get("latitude") is not None else None,
            "status": row["status"],
            "description": row.get("description"),
        }
        if row["action"] == "UPDATE":
            intersection = existing.get(row["code"])
            if intersection is None:
                raise ConflictError(f"路口 {row['code']} 已不存在，请重新上传校验")
            for key, value in values.items():
                setattr(intersection, key, value)
            updated += 1
        else:
            intersection = Intersection(code=row["code"], **values)
            db.add(intersection)
            created += 1
        intersection_map[row["code"]] = intersection
    db.flush()

    device_codes = {row["device_code"] for row in device_rows}
    device_codes.discard(None)
    existing_devices: dict[tuple[uuid.UUID, str], Device] = {}
    intersection_ids = [item.id for item in intersection_map.values() if item.id is not None]
    if intersection_ids and device_codes:
        devices = db.scalars(
            select(Device).where(
                Device.intersection_id.in_(intersection_ids),
                Device.device_code.in_(device_codes),
            )
        )
        existing_devices = {(device.intersection_id, device.device_code): device for device in devices}

    devices_created = devices_updated = 0
    for row in device_rows:
        intersection = intersection_map.get(row["intersection_code"])
        if intersection is None:
            raise ConflictError(f"路口 {row['intersection_code']} 不存在，无法写入设备")
        device_type = type_map.get(row["device_type_code"])
        if device_type is None:
            raise ConflictError(f"设备类型 {row['device_type_code']} 已不存在，请重新上传校验")
        values = {
            "device_type_id": device_type.id,
            "device_name": row["device_name"],
            "manufacturer": row.get("manufacturer"),
            "model": row.get("model"),
            "serial_number": row.get("serial_number"),
            "mac_address": row.get("mac_address"),
            "status": row["status"],
            "description": row.get("description"),
        }
        if row["action"] == "UPDATE":
            device = existing_devices.get((intersection.id, row["device_code"]))
            if device is None:
                raise ConflictError(
                    f"设备 {row['intersection_code']}/{row['device_code']} 已不存在，请重新上传校验"
                )
            for key, value in values.items():
                setattr(device, key, value)
            devices_updated += 1
        else:
            device = Device(
                intersection_id=intersection.id,
                device_code=row["device_code"],
                **values,
            )
            db.add(device)
            devices_created += 1
        existing_devices[(intersection.id, row["device_code"])] = device
    db.flush()

    return {
        "intersections_created": created,
        "intersections_updated": updated,
        "devices_created": devices_created,
        "devices_updated": devices_updated,
    }


def commit_job(db: Session, job: ImportJob, *, operator: str | None = None) -> dict[str, Any]:
    """在保存点内原子写入全部行；任一行失败则整体回滚并标记 ROLLED_BACK。"""
    if job.status == "COMMITTED":
        raise ConflictError("该导入任务已提交", details={"job_no": job.job_no})
    if job.status != "READY":
        raise ConflictError(
            "仅预校验通过的任务可以提交",
            details={"job_no": job.job_no, "status": job.status},
        )

    rows = (job.sheet_summary or {}).get(ROWS_KEY) or {}
    job.status = "COMMITTING"
    job.started_at = job.started_at or _now()
    db.flush()

    savepoint = db.begin_nested()
    try:
        counts = _apply_rows(db, rows)
        savepoint.commit()
    except Exception as exc:  # 边界：约束冲突或并发变更，整体回滚
        savepoint.rollback()
        logger.exception("导入任务 %s 提交失败，已整体回滚", job.job_no)
        job.status = "ROLLED_BACK"
        job.message = f"提交失败，已整体回滚：{str(exc)[:300]}"
        job.finished_at = _now()
        record_audit(
            db,
            operator=operator,
            operation_type="IMPORT",
            business_type="import_job",
            business_id=job.job_no,
            new_value={"status": "ROLLED_BACK", "error": str(exc)[:500]},
            reason="Excel 批量导入提交失败回滚",
        )
        db.flush()
        return detail_payload(db, job)

    job.status = "COMMITTED"
    job.message = (
        f"导入完成：路口新建 {counts['intersections_created']} 条、"
        f"更新 {counts['intersections_updated']} 条；"
        f"设备新建 {counts['devices_created']} 条、更新 {counts['devices_updated']} 条"
    )
    job.finished_at = _now()
    record_audit(
        db,
        operator=operator,
        operation_type="IMPORT",
        business_type="import_job",
        business_id=job.job_no,
        new_value={"status": "COMMITTED", **counts},
        reason="Excel 批量导入提交",
    )
    db.flush()
    return detail_payload(db, job)
