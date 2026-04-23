import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.shared.web.date_range import to_business_day_end, to_business_day_start
from app.modules.finance.contracts.finance import (
    FinancialAgingOut,
    FinancialMetaOut,
    FinancialRelatedOrderOption,
    FinancialRecordListResponse,
    FinancialRecordOut,
    FinancialRecordPaymentInput,
    FinancialStatementOut,
    FinancialRecordUpsert,
    FinancialStatsOut,
)
from app.modules.finance.application.finance_service import FinanceService
from app.modules.identity.application.auth_service import ManageFinanceDep

router = APIRouter(prefix="/financial-records", tags=["financial-records"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageFinanceDep) -> FinanceService:
    return FinanceService(db, current_user)


ServiceDep = Annotated[FinanceService, Depends(get_service)]

@router.get("", response_model=FinancialRecordListResponse)
async def list_financial_records(
    service: ServiceDep,
    entry_type: str | None = Query(None),
    category: str | None = Query(None),
    status: str | None = Query(None),
    counterparty_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> FinancialRecordListResponse:
    return await service.list_records(
        entry_type=entry_type,
        category=category,
        status=status,
        counterparty_name=counterparty_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=FinancialStatsOut)
async def get_financial_stats(service: ServiceDep) -> FinancialStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=FinancialMetaOut)
async def get_financial_meta(service: ServiceDep) -> FinancialMetaOut:
    return await service.get_meta()


@router.get("/related-order-options", response_model=list[FinancialRelatedOrderOption])
async def list_financial_related_order_options(
    service: ServiceDep,
    related_order_type: str = Query(...),
    search: str | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
) -> list[FinancialRelatedOrderOption]:
    return await service.list_related_order_options(
        related_order_type=related_order_type,
        search=search,
        limit=limit,
    )


@router.get("/statement", response_model=FinancialStatementOut)
async def get_financial_statement(
    service: ServiceDep,
    counterparty_name: str = Query(...),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
) -> FinancialStatementOut:
    return await service.get_statement(
        counterparty_name=counterparty_name,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
    )


@router.get("/aging", response_model=FinancialAgingOut)
async def get_financial_aging(
    service: ServiceDep,
    entry_type: str = Query("全部"),
    counterparty_name: str | None = Query(None),
    as_of_date: date | None = Query(None),
) -> FinancialAgingOut:
    return await service.get_aging(
        entry_type=entry_type,
        counterparty_name=counterparty_name,
        as_of_date=to_business_day_end(as_of_date),
    )


@router.post("", response_model=FinancialRecordOut, status_code=status.HTTP_201_CREATED)
async def create_financial_record(
    data: FinancialRecordUpsert, service: ServiceDep
) -> FinancialRecordOut:
    return await service.create_record(data)


@router.get("/{record_id}", response_model=FinancialRecordOut)
async def get_financial_record(
    record_id: uuid.UUID, service: ServiceDep
) -> FinancialRecordOut:
    return await service.get_record(record_id)


@router.put("/{record_id}", response_model=FinancialRecordOut)
async def update_financial_record(
    record_id: uuid.UUID, data: FinancialRecordUpsert, service: ServiceDep
) -> FinancialRecordOut:
    return await service.update_record(record_id, data)


@router.post("/{record_id}/pay", response_model=FinancialRecordOut)
async def pay_financial_record(
    record_id: uuid.UUID, data: FinancialRecordPaymentInput, service: ServiceDep
) -> FinancialRecordOut:
    return await service.pay_record(record_id, data)


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_financial_record(record_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_record(record_id)
