"""Excel 批量导入接口：模板下载、上传预校验、错误报告与提交。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.errors import ValidationAppError
from app.core.security import PLANNING_ROLES, UserContext
from app.db import get_db
from app.schemas.pagination import PageParams
from app.services.imports import importer
from app.services.imports.template import build_template

router = APIRouter(prefix="/imports", tags=["imports"])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ImportMode = Literal["CREATE", "UPDATE", "INCREMENTAL"]


@router.get("/template", summary="下载 Excel 导入模板")
def template_api(user: UserContext = Depends(get_current_user)) -> Response:
    return Response(
        content=build_template(),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": 'attachment; filename="intersection-import-template.xlsx"'},
    )


@router.get("", summary="导入任务列表（分页）")
def list_api(
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return importer.list_jobs(db, params=params).as_dict()


@router.post("", status_code=201, summary="上传 Excel 并完成预校验")
async def upload_api(
    file: UploadFile = File(..., description="仅支持 .xlsx"),
    mode: ImportMode = Form(default="CREATE", description="CREATE/UPDATE/INCREMENTAL"),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    file_name = (file.filename or "").strip()
    if not file_name.lower().endswith(".xlsx"):
        raise ValidationAppError("仅支持 .xlsx 文件，请使用导入模板填写后另存为 Excel 工作簿")
    content = await file.read()
    if not content:
        raise ValidationAppError("上传文件为空")
    if len(content) > importer.MAX_FILE_BYTES:
        raise ValidationAppError("文件超过 10MB 限制，请拆分后重新上传")

    job = importer.create_import_job(
        db,
        file_name=file_name,
        content=content,
        mode=mode,
        operator=user.username,
    )
    db.commit()
    return importer.detail_payload(db, job)


@router.get("/{job_id}", summary="导入任务详情与错误预览")
def detail_api(
    job_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return importer.detail_payload(db, importer.get_job(db, job_id))


@router.get("/{job_id}/errors", summary="导入错误明细（分页）")
def errors_api(
    job_id: UUID,
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return importer.list_errors(db, job_id, params=params).as_dict()


@router.get("/{job_id}/error-report", summary="下载导入错误报告 CSV")
def error_report_api(
    job_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> Response:
    job = importer.get_job(db, job_id)
    return Response(
        content=importer.error_report_csv(db, job).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="import-errors-{job.job_no}.csv"'},
    )


@router.post("/{job_id}/commit", summary="提交导入任务（原子写入，失败整体回滚）")
def commit_api(
    job_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*PLANNING_ROLES)),
) -> dict:
    job = importer.get_job(db, job_id)
    result = importer.commit_job(db, job, operator=user.username)
    db.commit()
    return result
