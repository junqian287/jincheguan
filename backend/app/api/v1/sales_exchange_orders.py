import uuid
from datetime import date, datetime, time, timezone
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.sales_exchange import (
    SalesExchangeMetaOut,
    SalesExchangeOrderDetailOut,
    SalesExchangeOrderListResponse,
    SalesExchangeOrderUpsert,
    SalesExchangeStatsOut,
)
from app.services.auth_service import CurrentUserDep
from app.services.sales_exchange_service import SalesExchangeService

router = APIRouter(prefix="/sales-exchange-orders", tags=["sales-exchange-orders"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: CurrentUserDep) -> SalesExchangeService:
    return SalesExchangeService(db, current_user)


ServiceDep = Annotated[SalesExchangeService, Depends(get_service)]


def _to_start_datetime(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _to_end_datetime(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.max, tzinfo=timezone.utc)


@router.get("", response_model=SalesExchangeOrderListResponse)
async def list_sales_exchange_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    customer_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> SalesExchangeOrderListResponse:
    return await service.list_orders(
        status=status,
        customer_name=customer_name,
        search=search,
        start_date=_to_start_datetime(start_date),
        end_date=_to_end_datetime(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=SalesExchangeStatsOut)
async def get_sales_exchange_stats(service: ServiceDep) -> SalesExchangeStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=SalesExchangeMetaOut)
async def get_sales_exchange_meta(
    service: ServiceDep,
    customer_name: str | None = Query(None),
) -> SalesExchangeMetaOut:
    return await service.get_meta(customer_name=customer_name)


@router.post("", response_model=SalesExchangeOrderDetailOut, status_code=201)
async def create_sales_exchange_draft(
    data: SalesExchangeOrderUpsert, service: ServiceDep
) -> SalesExchangeOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=SalesExchangeOrderDetailOut, status_code=201)
async def confirm_new_sales_exchange_order(
    data: SalesExchangeOrderUpsert, service: ServiceDep
) -> SalesExchangeOrderDetailOut:
    return await service.confirm_new(data)


@router.get("/{order_id}", response_model=SalesExchangeOrderDetailOut)
async def get_sales_exchange_order(
    order_id: uuid.UUID, service: ServiceDep
) -> SalesExchangeOrderDetailOut:
    return await service.get_order(order_id)


@router.put("/{order_id}", response_model=SalesExchangeOrderDetailOut)
async def update_sales_exchange_draft(
    order_id: uuid.UUID, data: SalesExchangeOrderUpsert, service: ServiceDep
) -> SalesExchangeOrderDetailOut:
    return await service.update_draft(order_id, data)


@router.post("/{order_id}/confirm", response_model=SalesExchangeOrderDetailOut)
async def confirm_existing_sales_exchange_order(
    order_id: uuid.UUID,
    service: ServiceDep,
    data: SalesExchangeOrderUpsert | None = Body(default=None),
) -> SalesExchangeOrderDetailOut:
    return await service.confirm_existing(order_id, data)


@router.delete("/{order_id}", status_code=204)
async def delete_sales_exchange_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)
