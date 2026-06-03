from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.application.audit_log_service import AuditLogService
from app.modules.audit.contracts.audit_log import AuditLogListResponse
from app.modules.identity.application.auth_service import PlatformAdminDep
from app.shared.db.database import get_db
from app.shared.web.date_range import to_business_day_end, to_business_day_start

router = APIRouter(prefix="/platform/audit-logs", tags=["platform"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: PlatformAdminDep) -> AuditLogService:
    return AuditLogService(db, current_user)


ServiceDep = Annotated[AuditLogService, Depends(get_service)]


@router.get("", response_model=AuditLogListResponse)
async def list_platform_audit_logs(
    _: PlatformAdminDep,
    service: ServiceDep,
    action: str | None = Query(None),
    resource_type: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> AuditLogListResponse:
    return await service.list_platform_logs(
        action=action,
        resource_type=resource_type,
        search=search,
        start_at=to_business_day_start(start_date),
        end_at=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )
