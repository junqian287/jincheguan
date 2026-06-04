from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.application.auth_service import ManageFinanceDep
from app.modules.reporting.application.profit_report_service import ProfitReportService
from app.modules.reporting.contracts.profit import ProfitLineListResponse, ProfitSummaryOut
from app.shared.db.database import get_db
from app.shared.web.date_range import to_business_day_end, to_business_day_start

router = APIRouter(prefix="/profit", tags=["profit"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageFinanceDep) -> ProfitReportService:
    return ProfitReportService(db, current_user)


ServiceDep = Annotated[ProfitReportService, Depends(get_service)]


@router.get("/summary", response_model=ProfitSummaryOut)
async def get_profit_summary(
    service: ServiceDep,
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    business_type: str | None = Query(None),
    event_type: str | None = Query(None),
    search: str | None = Query(None),
) -> ProfitSummaryOut:
    return await service.get_summary(
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        business_type=business_type,
        event_type=event_type,
        search=search,
    )


@router.get("/lines", response_model=ProfitLineListResponse)
async def list_profit_lines(
    service: ServiceDep,
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    business_type: str | None = Query(None),
    event_type: str | None = Query(None),
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> ProfitLineListResponse:
    return await service.list_lines(
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        business_type=business_type,
        event_type=event_type,
        search=search,
        skip=skip,
        limit=limit,
    )
