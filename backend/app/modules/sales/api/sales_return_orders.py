import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.date_range import to_business_day_end, to_business_day_start
from app.shared.web.idempotency import IdempotencyKeyDep
from app.shared.db.database import get_db
from app.modules.sales.contracts.sales_return import (
    SalesReturnMetaOut,
    SalesReturnOrderDetailOut,
    SalesReturnOrderListResponse,
    SalesReturnOrderUpsert,
    SalesReturnSourceOrderOption,
    SalesReturnStatsOut,
)
from app.modules.identity.application.auth_service import ManageSalesDep
from app.modules.sales.application.sales_return_service import SalesReturnService

router = APIRouter(prefix="/sales-return-orders", tags=["sales-return-orders"])
DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageSalesDep) -> SalesReturnService:
    return SalesReturnService(db, current_user)


ServiceDep = Annotated[SalesReturnService, Depends(get_service)]

@router.get("", response_model=SalesReturnOrderListResponse)
async def list_sales_return_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    business_type: str | None = Query(None),
    customer_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> SalesReturnOrderListResponse:
    return await service.list_orders(
        status=status,
        business_type=business_type,
        customer_name=customer_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=SalesReturnStatsOut)
async def get_sales_return_stats(
    service: ServiceDep,
    business_type: str | None = Query(None),
) -> SalesReturnStatsOut:
    return await service.get_stats(business_type=business_type)


@router.get("/meta", response_model=SalesReturnMetaOut)
async def get_sales_return_meta(
    service: ServiceDep,
    business_type: str | None = Query(None),
) -> SalesReturnMetaOut:
    return await service.get_meta(business_type=business_type)


@router.get("/returnable-orders", response_model=list[SalesReturnSourceOrderOption])
async def list_sales_return_returnable_orders(
    service: ServiceDep,
    customer_name: str = Query(...),
    business_type: str | None = Query(None),
) -> list[SalesReturnSourceOrderOption]:
    return await service.list_returnable_orders(customer_name, business_type=business_type)


@router.post("", response_model=SalesReturnOrderDetailOut, status_code=201)
async def create_sales_return_draft(
    data: SalesReturnOrderUpsert, service: ServiceDep
) -> SalesReturnOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=SalesReturnOrderDetailOut, status_code=201)
async def confirm_new_sales_return_order(
    data: SalesReturnOrderUpsert,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
) -> SalesReturnOrderDetailOut:
    return await service.confirm_new(data, idempotency_key=idempotency_key)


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
    order_id: uuid.UUID,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
    data: SalesReturnOrderUpsert | None = Body(default=None),
) -> SalesReturnOrderDetailOut:
    return await service.confirm_existing(order_id, data, idempotency_key=idempotency_key)


@router.post("/{order_id}/void", response_model=SalesReturnOrderDetailOut)
async def void_sales_return_order(
    order_id: uuid.UUID,
    service: ServiceDep,
) -> SalesReturnOrderDetailOut:
    return await service.void_confirmed(order_id)


@router.delete("/{order_id}", status_code=204)
async def delete_sales_return_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)
