import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.date_range import to_business_day_end, to_business_day_start
from app.shared.web.idempotency import IdempotencyKeyDep
from app.shared.db.database import get_db
from app.modules.sales.contracts.sales_exchange import (
    SalesExchangeFrameOptionsOut,
    SalesExchangeMetaOut,
    SalesExchangeOrderDetailOut,
    SalesExchangeOrderListResponse,
    SalesExchangeOrderUpsert,
    SalesExchangeProductOption,
    SalesExchangeStatsOut,
    SalesExchangeVehicleOption,
)
from app.modules.identity.application.auth_service import ManageSalesDep
from app.modules.sales.application.sales_exchange_service import SalesExchangeService

router = APIRouter(prefix="/sales-exchange-orders", tags=["sales-exchange-orders"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageSalesDep) -> SalesExchangeService:
    return SalesExchangeService(db, current_user)


ServiceDep = Annotated[SalesExchangeService, Depends(get_service)]

@router.get("", response_model=SalesExchangeOrderListResponse)
async def list_sales_exchange_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    business_type: str | None = Query(None),
    customer_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> SalesExchangeOrderListResponse:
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


@router.get("/stats", response_model=SalesExchangeStatsOut)
async def get_sales_exchange_stats(
    service: ServiceDep,
    business_type: str | None = Query(None),
) -> SalesExchangeStatsOut:
    return await service.get_stats(business_type=business_type)


@router.get("/meta", response_model=SalesExchangeMetaOut)
async def get_sales_exchange_meta(
    service: ServiceDep,
    business_type: str | None = Query(None),
) -> SalesExchangeMetaOut:
    return await service.get_meta(business_type=business_type)


@router.get("/target-vehicle-options", response_model=list[SalesExchangeVehicleOption])
async def list_sales_exchange_target_vehicle_options(
    service: ServiceDep,
    search: str | None = Query(None),
    limit: int = Query(200, ge=1, le=400),
) -> list[SalesExchangeVehicleOption]:
    return await service.list_target_vehicle_options(search=search, limit=limit)


@router.get("/target-product-options", response_model=list[SalesExchangeProductOption])
async def list_sales_exchange_target_product_options(
    service: ServiceDep,
    vehicle_id: uuid.UUID = Query(...),
) -> list[SalesExchangeProductOption]:
    return await service.list_target_product_options(vehicle_id)


@router.get("/target-frame-options", response_model=SalesExchangeFrameOptionsOut)
async def get_sales_exchange_target_frame_options(
    service: ServiceDep,
    sku_id: uuid.UUID = Query(...),
) -> SalesExchangeFrameOptionsOut:
    return await service.get_target_frame_options(sku_id)


@router.post("", response_model=SalesExchangeOrderDetailOut, status_code=201)
async def create_sales_exchange_draft(
    data: SalesExchangeOrderUpsert, service: ServiceDep
) -> SalesExchangeOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=SalesExchangeOrderDetailOut, status_code=201)
async def confirm_new_sales_exchange_order(
    data: SalesExchangeOrderUpsert,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
) -> SalesExchangeOrderDetailOut:
    return await service.confirm_new(data, idempotency_key=idempotency_key)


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
    idempotency_key: IdempotencyKeyDep = None,
    data: SalesExchangeOrderUpsert | None = Body(default=None),
) -> SalesExchangeOrderDetailOut:
    return await service.confirm_existing(order_id, data, idempotency_key=idempotency_key)


@router.post("/{order_id}/void", response_model=SalesExchangeOrderDetailOut)
async def void_sales_exchange_order(
    order_id: uuid.UUID,
    service: ServiceDep,
) -> SalesExchangeOrderDetailOut:
    return await service.void_confirmed(order_id)


@router.delete("/{order_id}", status_code=204)
async def delete_sales_exchange_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)
