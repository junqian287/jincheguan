import uuid
from datetime import date, datetime, time, timezone
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.sales_return import (
    SalesReturnMetaOut,
    SalesReturnOrderDetailOut,
    SalesReturnOrderListResponse,
    SalesReturnOrderUpsert,
    SalesReturnStatsOut,
)
from app.services.auth_service import CurrentUserDep
from app.services.sales_return_service import SalesReturnService

router = APIRouter(prefix="/sales-return-orders", tags=["sales-return-orders"])
DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: CurrentUserDep) -> SalesReturnService:
    return SalesReturnService(db, current_user)


ServiceDep = Annotated[SalesReturnService, Depends(get_service)]


def _to_start_datetime(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _to_end_datetime(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.max, tzinfo=timezone.utc)


@router.get("", response_model=SalesReturnOrderListResponse)
async def list_sales_return_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    customer_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> SalesReturnOrderListResponse:
    return await service.list_orders(
        status=status,
        customer_name=customer_name,
        search=search,
        start_date=_to_start_datetime(start_date),
        end_date=_to_end_datetime(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=SalesReturnStatsOut)
async def get_sales_return_stats(service: ServiceDep) -> SalesReturnStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=SalesReturnMetaOut)
async def get_sales_return_meta(
    service: ServiceDep,
    customer_name: str | None = Query(None),
) -> SalesReturnMetaOut:
    return await service.get_meta(customer_name=customer_name)


@router.post("", response_model=SalesReturnOrderDetailOut, status_code=201)
async def create_sales_return_draft(
    data: SalesReturnOrderUpsert, service: ServiceDep
) -> SalesReturnOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=SalesReturnOrderDetailOut, status_code=201)
async def confirm_new_sales_return_order(
    data: SalesReturnOrderUpsert, service: ServiceDep
) -> SalesReturnOrderDetailOut:
    return await service.confirm_new(data)


@router.get("/{order_id}", response_model=SalesReturnOrderDetailOut)
async def get_sales_return_order(
    order_id: uuid.UUID, service: ServiceDep
) -> SalesReturnOrderDetailOut:
    return await service.get_order(order_id)


@router.put("/{order_id}", response_model=SalesReturnOrderDetailOut)
async def update_sales_return_draft(
    order_id: uuid.UUID, data: SalesReturnOrderUpsert, service: ServiceDep
) -> SalesReturnOrderDetailOut:
    return await service.update_draft(order_id, data)


@router.post("/{order_id}/confirm", response_model=SalesReturnOrderDetailOut)
async def confirm_existing_sales_return_order(
    order_id: uuid.UUID, service: ServiceDep, data: SalesReturnOrderUpsert | None = Body(default=None)
) -> SalesReturnOrderDetailOut:
    return await service.confirm_existing(order_id, data)


@router.delete("/{order_id}", status_code=204)
async def delete_sales_return_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)


@router.post("/{order_id}/void", response_model=SalesReturnOrderDetailOut)
async def void_sales_return_order(
    order_id: uuid.UUID, service: ServiceDep
) -> SalesReturnOrderDetailOut:
    return await service.void_order(order_id)
