"""告警接口：列表、详情、确认、解决与转工单。"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.pagination import page_params
from app.core.security import OPERATION_ROLES, UserContext
from app.db import get_db
from app.schemas.monitoring import AlertResolve, AlertToWorkOrder, AlertUpsert
from app.schemas.pagination import PageParams
from app.services.monitoring.alerts import (
    acknowledge_alert,
    alert_summary,
    convert_to_work_order,
    get_alert_detail,
    list_alerts,
    resolve_alert,
    upsert_alert,
)

router = APIRouter(prefix="/alerts", tags=["alerts"])

AlertSeverity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
AlertStatus = Literal["OPEN", "ACKNOWLEDGED", "RESOLVED", "CLOSED"]


@router.get("", summary="告警列表（分页）")
def list_alerts_api(
    keyword: str | None = Query(default=None, max_length=100),
    status: AlertStatus | None = Query(default=None),
    severity: AlertSeverity | None = Query(default=None),
    asset_id: UUID | None = Query(default=None),
    source_id: UUID | None = Query(default=None),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return list_alerts(
        db,
        params=params,
        keyword=keyword,
        status=status,
        severity=severity,
        asset_id=asset_id,
        source_id=source_id,
    ).as_dict()


@router.post("", summary="告警上报（按外部告警号幂等）")
def upsert_alert_api(
    payload: AlertUpsert,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = upsert_alert(db, payload, operator=user.username)
    db.commit()
    return result


@router.get("/summary", summary="告警统计")
def alert_summary_api(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return alert_summary(db)


@router.get("/{alert_id}", summary="告警详情")
def alert_detail_api(
    alert_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> dict:
    return get_alert_detail(db, alert_id)


@router.post("/{alert_id}/acknowledge", summary="确认告警")
def acknowledge_alert_api(
    alert_id: UUID,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = acknowledge_alert(db, alert_id, operator=user.username)
    db.commit()
    return result


@router.post("/{alert_id}/resolve", summary="解决告警")
def resolve_alert_api(
    alert_id: UUID,
    payload: AlertResolve | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = resolve_alert(db, alert_id, payload, operator=user.username)
    db.commit()
    return result


@router.post("/{alert_id}/work-order", summary="告警转工单")
def convert_to_work_order_api(
    alert_id: UUID,
    payload: AlertToWorkOrder,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles(*OPERATION_ROLES)),
) -> dict:
    result = convert_to_work_order(db, alert_id, payload, operator=user.username)
    db.commit()
    return result
