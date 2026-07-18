import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.date_range import to_business_day_end, to_business_day_start
from app.shared.web.idempotency import IdempotencyKeyDep
from app.shared.db.database import get_db
from app.modules.procurement.contracts.purchase_exchange import (
    PurchaseExchangeMetaOut,
    PurchaseExchangeOrderDetailOut,
    PurchaseExchangeOrderListResponse,
    PurchaseExchangeOrderUpsert,
    PurchaseExchangeProductOption,
    PurchaseExchangeSourceDetailOut,
    PurchaseExchangeSourceStockInOrderOut,
    PurchaseExchangeStatsOut,
    PurchaseExchangeVehicleOption,
)
from app.modules.identity.application.auth_service import ManagePurchasesDep
from app.modules.procurement.application.purchase_exchange_service import PurchaseExchangeService

router = APIRouter(prefix="/purchase-exchange-orders", tags=["purchase-exchange-orders"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManagePurchasesDep) -> PurchaseExchangeService:
    return PurchaseExchangeService(db, current_user)


ServiceDep = Annotated[PurchaseExchangeService, Depends(get_service)]

@router.get("", response_model=PurchaseExchangeOrderListResponse)
async def list_purchase_exchange_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    supplier_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> PurchaseExchangeOrderListResponse:
    return await service.list_orders(
        status=status,
        supplier_name=supplier_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=PurchaseExchangeStatsOut)
async def get_purchase_exchange_stats(service: ServiceDep) -> PurchaseExchangeStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=PurchaseExchangeMetaOut)
async def get_purchase_exchange_meta(service: ServiceDep) -> PurchaseExchangeMetaOut:
    return await service.get_meta()


@router.get("/vehicle-options", response_model=list[PurchaseExchangeVehicleOption])
async def list_purchase_exchange_vehicle_options(
    service: ServiceDep,
    search: str | None = Query(None),
    limit: int = Query(300, ge=1, le=500),
) -> list[PurchaseExchangeVehicleOption]:
    return await service.list_vehicle_options(search=search, limit=limit)


@router.get("/product-options", response_model=list[PurchaseExchangeProductOption])
async def list_purchase_exchange_product_options(
    service: ServiceDep,
    vehicle_id: uuid.UUID = Query(...),
) -> list[PurchaseExchangeProductOption]:
    return await service.list_product_options(vehicle_id)


@router.get("/source-stock-in-orders", response_model=list[PurchaseExchangeSourceStockInOrderOut])
async def list_purchase_exchange_source_stock_in_orders(
    service: ServiceDep,
    supplier_name: str | None = Query(None),
    search: str | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
) -> list[PurchaseExchangeSourceStockInOrderOut]:
    return await service.list_source_stock_in_orders(
        supplier_name=supplier_name,
        search=search,
        limit=limit,
    )


@router.get("/source-stock-in-orders/{source_order_id}", response_model=PurchaseExchangeSourceDetailOut)
async def get_purchase_exchange_source_stock_in_detail(
    source_order_id: uuid.UUID,
    service: ServiceDep,
) -> PurchaseExchangeSourceDetailOut:
    return await service.get_source_stock_in_detail(source_order_id)


@router.post("", response_model=PurchaseExchangeOrderDetailOut, status_code=201)
async def create_purchase_exchange_draft(
    data: PurchaseExchangeOrderUpsert, service: ServiceDep
) -> PurchaseExchangeOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=PurchaseExchangeOrderDetailOut, status_code=201)
async def confirm_new_purchase_exchange_order(
    data: PurchaseExchangeOrderUpsert,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
) -> PurchaseExchangeOrderDetailOut:
    return await service.confirm_new(data, idempotency_key=idempotency_key)


@router.get("/{order_id}", response_model=PurchaseExchangeOrderDetailOut)
async def get_purchase_exchange_order(
    order_id: uuid.UUID, service: ServiceDep
) -> PurchaseExchangeOrderDetailOut:
    return await service.get_order(order_id)


@router.put("/{order_id}", response_model=PurchaseExchangeOrderDetailOut)
async def update_purchase_exchange_draft(
    order_id: uuid.UUID, data: PurchaseExchangeOrderUpsert, service: ServiceDep
) -> PurchaseExchangeOrderDetailOut:
    return await service.update_draft(order_id, data)


@router.post("/{order_id}/confirm", response_model=PurchaseExchangeOrderDetailOut)
async def confirm_existing_purchase_exchange_order(
    order_id: uuid.UUID,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
    data: PurchaseExchangeOrderUpsert | None = Body(default=None),
) -> PurchaseExchangeOrderDetailOut:
    return await service.confirm_existing(order_id, data, idempotency_key=idempotency_key)


@router.post("/{order_id}/void", response_model=PurchaseExchangeOrderDetailOut)
async def void_purchase_exchange_order(
    order_id: uuid.UUID,
    service: ServiceDep,
) -> PurchaseExchangeOrderDetailOut:
    return await service.void_confirmed(order_id)


@router.delete("/{order_id}", status_code=204)
async def delete_purchase_exchange_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)
