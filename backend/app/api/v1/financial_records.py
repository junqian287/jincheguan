import uuid
from datetime import date, datetime, time, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.finance import (
    FinancialMetaOut,
    FinancialRecordListResponse,
    FinancialRecordOut,
    FinancialRecordUpsert,
    FinancialStatsOut,
)
from app.services.finance_service import FinanceService
from app.services.auth_service import CurrentUserDep

router = APIRouter(prefix="/financial-records", tags=["financial-records"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: CurrentUserDep) -> FinanceService:
    return FinanceService(db, current_user)


ServiceDep = Annotated[FinanceService, Depends(get_service)]


def _to_start_datetime(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _to_end_datetime(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.max, tzinfo=timezone.utc)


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
        start_date=_to_start_datetime(start_date),
        end_date=_to_end_datetime(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=FinancialStatsOut)
async def get_financial_stats(service: ServiceDep) -> FinancialStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=FinancialMetaOut)
async def get_financial_meta(service: ServiceDep) -> FinancialMetaOut:
    return await service.get_meta()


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


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_financial_record(record_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_record(record_id)
