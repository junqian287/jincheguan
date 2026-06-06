import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.date_range import to_business_day_end, to_business_day_start
from app.shared.web.idempotency import IdempotencyKeyDep
from app.shared.db.database import get_db
from app.modules.sales.contracts.stock_out import (
    StockOutFrameOptionsOut,
    StockOutMetaOut,
    StockOutProductOption,
    StockOutVehicleOption,
    StockOutOrderDetailOut,
    StockOutOrderListResponse,
    StockOutOrderUpsert,
    StockOutStatsOut,
)
from app.modules.identity.application.auth_service import ManageSalesDep
from app.modules.sales.application.stock_out_service import StockOutService

router = APIRouter(prefix="/stock-out-orders", tags=["stock-out-orders"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageSalesDep) -> StockOutService:
    return StockOutService(db, current_user)


ServiceDep = Annotated[StockOutService, Depends(get_service)]

@router.get("", response_model=StockOutOrderListResponse)
async def list_stock_out_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    outbound_type: str | None = Query(None),
    customer_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> StockOutOrderListResponse:
    return await service.list_orders(
        status=status,
        outbound_type=outbound_type,
        customer_name=customer_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=StockOutStatsOut)
async def get_stock_out_stats(
    service: ServiceDep,
    business_type: str | None = Query(None),
) -> StockOutStatsOut:
    return await service.get_stats(business_type=business_type)


@router.get("/meta", response_model=StockOutMetaOut)
async def get_stock_out_meta(
    service: ServiceDep,
    business_type: str | None = Query(None),
) -> StockOutMetaOut:
    return await service.get_meta(business_type=business_type)


@router.get("/vehicle-options", response_model=list[StockOutVehicleOption])
async def list_stock_out_vehicle_options(
    service: ServiceDep,
    search: str | None = Query(None),
    limit: int = Query(80, ge=1, le=120),
) -> list[StockOutVehicleOption]:
    return await service.list_vehicle_options(search=search, limit=limit)


@router.get("/product-options", response_model=list[StockOutProductOption])
async def list_stock_out_product_options(
    service: ServiceDep,
    vehicle_id: uuid.UUID = Query(...),
) -> list[StockOutProductOption]:
    return await service.list_product_options(vehicle_id)


@router.get("/frame-options", response_model=StockOutFrameOptionsOut)
async def get_stock_out_frame_options(
    service: ServiceDep,
    sku_id: uuid.UUID = Query(...),
    warehouse_name: str | None = Query(None),
) -> StockOutFrameOptionsOut:
    return await service.get_frame_options(sku_id, warehouse_name=warehouse_name)


@router.post("", response_model=StockOutOrderDetailOut, status_code=201)
async def create_stock_out_draft(
    data: StockOutOrderUpsert, service: ServiceDep
) -> StockOutOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=StockOutOrderDetailOut, status_code=201)
async def confirm_new_stock_out_order(
    data: StockOutOrderUpsert,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
) -> StockOutOrderDetailOut:
    return await service.confirm_new(data, idempotency_key=idempotency_key)


@router.get("/{order_id}", response_model=StockOutOrderDetailOut)
async def get_stock_out_order(
    order_id: uuid.UUID, service: ServiceDep
) -> StockOutOrderDetailOut:
    return await service.get_order(order_id)


@router.put("/{order_id}", response_model=StockOutOrderDetailOut)
async def update_stock_out_draft(
    order_id: uuid.UUID, data: StockOutOrderUpsert, service: ServiceDep
) -> StockOutOrderDetailOut:
    return await service.update_draft(order_id, data)


@router.post("/{order_id}/confirm", response_model=StockOutOrderDetailOut)
async def confirm_existing_stock_out_order(
    order_id: uuid.UUID,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
    data: StockOutOrderUpsert | None = Body(default=None),
) -> StockOutOrderDetailOut:
    return await service.confirm_existing(order_id, data, idempotency_key=idempotency_key)


@router.post("/{order_id}/void", response_model=StockOutOrderDetailOut)
async def void_stock_out_order(order_id: uuid.UUID, service: ServiceDep) -> StockOutOrderDetailOut:
    return await service.void_confirmed(order_id)


@router.delete("/{order_id}", status_code=204)
async def delete_stock_out_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)
