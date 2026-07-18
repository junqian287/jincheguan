import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.date_range import to_business_day_end, to_business_day_start
from app.shared.web.idempotency import IdempotencyKeyDep
from app.shared.db.database import get_db
from app.modules.procurement.contracts.purchase_return import (
    PurchaseReturnMetaOut,
    PurchaseReturnOrderDetailOut,
    PurchaseReturnOrderListResponse,
    PurchaseReturnOrderUpsert,
    PurchaseReturnProductOption,
    PurchaseReturnSourceDetailOut,
    PurchaseReturnSourceStockInOrderOut,
    PurchaseReturnStatsOut,
    PurchaseReturnVehicleOption,
)
from app.modules.identity.application.auth_service import ManagePurchasesDep
from app.modules.procurement.application.purchase_return_service import PurchaseReturnService

router = APIRouter(prefix="/purchase-return-orders", tags=["purchase-return-orders"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManagePurchasesDep) -> PurchaseReturnService:
    return PurchaseReturnService(db, current_user)


ServiceDep = Annotated[PurchaseReturnService, Depends(get_service)]

@router.get("", response_model=PurchaseReturnOrderListResponse)
async def list_purchase_return_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    supplier_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> PurchaseReturnOrderListResponse:
    return await service.list_orders(
        status=status,
        supplier_name=supplier_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=PurchaseReturnStatsOut)
async def get_purchase_return_stats(service: ServiceDep) -> PurchaseReturnStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=PurchaseReturnMetaOut)
async def get_purchase_return_meta(service: ServiceDep) -> PurchaseReturnMetaOut:
    return await service.get_meta()


@router.get("/vehicle-options", response_model=list[PurchaseReturnVehicleOption])
async def list_purchase_return_vehicle_options(
    service: ServiceDep,
    search: str | None = Query(None),
    limit: int = Query(300, ge=1, le=500),
) -> list[PurchaseReturnVehicleOption]:
    return await service.list_vehicle_options(search=search, limit=limit)


@router.get("/product-options", response_model=list[PurchaseReturnProductOption])
async def list_purchase_return_product_options(
    service: ServiceDep,
    vehicle_id: uuid.UUID = Query(...),
) -> list[PurchaseReturnProductOption]:
    return await service.list_product_options(vehicle_id)


@router.get("/source-stock-in-orders", response_model=list[PurchaseReturnSourceStockInOrderOut])
async def list_purchase_return_source_stock_in_orders(
    service: ServiceDep,
    supplier_name: str | None = Query(None),
    search: str | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
) -> list[PurchaseReturnSourceStockInOrderOut]:
    return await service.list_source_stock_in_orders(
        supplier_name=supplier_name,
        search=search,
        limit=limit,
    )


@router.get("/source-stock-in-orders/{source_order_id}", response_model=PurchaseReturnSourceDetailOut)
async def get_purchase_return_source_stock_in_detail(
    source_order_id: uuid.UUID,
    service: ServiceDep,
) -> PurchaseReturnSourceDetailOut:
    return await service.get_source_stock_in_detail(source_order_id)


@router.post("", response_model=PurchaseReturnOrderDetailOut, status_code=201)
async def create_purchase_return_draft(
    data: PurchaseReturnOrderUpsert, service: ServiceDep
) -> PurchaseReturnOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=PurchaseReturnOrderDetailOut, status_code=201)
async def confirm_new_purchase_return_order(
    data: PurchaseReturnOrderUpsert,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
) -> PurchaseReturnOrderDetailOut:
    return await service.confirm_new(data, idempotency_key=idempotency_key)


@router.get("/{order_id}", response_model=PurchaseReturnOrderDetailOut)
async def get_purchase_return_order(
    order_id: uuid.UUID, service: ServiceDep
) -> PurchaseReturnOrderDetailOut:
    return await service.get_order(order_id)


@router.put("/{order_id}", response_model=PurchaseReturnOrderDetailOut)
async def update_purchase_return_draft(
    order_id: uuid.UUID, data: PurchaseReturnOrderUpsert, service: ServiceDep
) -> PurchaseReturnOrderDetailOut:
    return await service.update_draft(order_id, data)


@router.post("/{order_id}/confirm", response_model=PurchaseReturnOrderDetailOut)
async def confirm_existing_purchase_return_order(
    order_id: uuid.UUID,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
    data: PurchaseReturnOrderUpsert | None = Body(default=None),
) -> PurchaseReturnOrderDetailOut:
    return await service.confirm_existing(order_id, data, idempotency_key=idempotency_key)


@router.post("/{order_id}/void", response_model=PurchaseReturnOrderDetailOut)
async def void_purchase_return_order(
    order_id: uuid.UUID,
    service: ServiceDep,
) -> PurchaseReturnOrderDetailOut:
    return await service.void_confirmed(order_id)


@router.delete("/{order_id}", status_code=204)
async def delete_purchase_return_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)
