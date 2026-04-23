import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.idempotency import IdempotencyKeyDep
from app.shared.web.date_range import to_business_day_end, to_business_day_start
from app.shared.db.database import get_db
from app.modules.procurement.contracts.purchase_order import (
    PurchaseOrderDetailOut,
    PurchaseOrderListResponse,
    PurchaseOrderMetaOut,
    PurchaseOrderProductOption,
    PurchaseOrderStatsOut,
    PurchaseOrderUpsert,
    PurchaseOrderVehicleOption,
)
from app.modules.identity.application.auth_service import ManagePurchasesDep
from app.modules.procurement.application.purchase_order_service import PurchaseOrderService

router = APIRouter(prefix="/purchase-orders", tags=["purchase-orders"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManagePurchasesDep) -> PurchaseOrderService:
    return PurchaseOrderService(db, current_user)


ServiceDep = Annotated[PurchaseOrderService, Depends(get_service)]

@router.get("", response_model=PurchaseOrderListResponse)
async def list_purchase_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    supplier_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> PurchaseOrderListResponse:
    return await service.list_orders(
        status=status,
        supplier_name=supplier_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=PurchaseOrderStatsOut)
async def get_purchase_order_stats(service: ServiceDep) -> PurchaseOrderStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=PurchaseOrderMetaOut)
async def get_purchase_order_meta(service: ServiceDep) -> PurchaseOrderMetaOut:
    return await service.get_meta()


@router.get("/vehicle-options", response_model=list[PurchaseOrderVehicleOption])
async def list_purchase_order_vehicle_options(
    service: ServiceDep,
    search: str | None = Query(None),
    limit: int = Query(300, ge=1, le=500),
) -> list[PurchaseOrderVehicleOption]:
    return await service.list_vehicle_options(search=search, limit=limit)


@router.get("/product-options", response_model=list[PurchaseOrderProductOption])
async def list_purchase_order_product_options(
    service: ServiceDep,
    vehicle_id: uuid.UUID = Query(...),
) -> list[PurchaseOrderProductOption]:
    return await service.list_product_options(vehicle_id)


@router.post("", response_model=PurchaseOrderDetailOut, status_code=201)
async def create_purchase_order_draft(
    data: PurchaseOrderUpsert, service: ServiceDep
) -> PurchaseOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=PurchaseOrderDetailOut, status_code=201)
async def confirm_new_purchase_order(
    data: PurchaseOrderUpsert,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
) -> PurchaseOrderDetailOut:
    return await service.confirm_new(data, idempotency_key=idempotency_key)


@router.get("/{order_id}", response_model=PurchaseOrderDetailOut)
async def get_purchase_order(order_id: uuid.UUID, service: ServiceDep) -> PurchaseOrderDetailOut:
    return await service.get_order(order_id)


@router.put("/{order_id}", response_model=PurchaseOrderDetailOut)
async def update_purchase_order_draft(
    order_id: uuid.UUID, data: PurchaseOrderUpsert, service: ServiceDep
) -> PurchaseOrderDetailOut:
    return await service.update_draft(order_id, data)


@router.post("/{order_id}/confirm", response_model=PurchaseOrderDetailOut)
async def confirm_existing_purchase_order(
    order_id: uuid.UUID,
    service: ServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
    data: PurchaseOrderUpsert | None = Body(default=None),
) -> PurchaseOrderDetailOut:
    return await service.confirm_existing(order_id, data, idempotency_key=idempotency_key)


@router.post("/{order_id}/void", response_model=PurchaseOrderDetailOut)
async def void_purchase_order(order_id: uuid.UUID, service: ServiceDep) -> PurchaseOrderDetailOut:
    return await service.void_order(order_id)


@router.post("/{order_id}/inbound", response_model=PurchaseOrderDetailOut)
async def mark_purchase_order_inbound(
    order_id: uuid.UUID, service: ServiceDep
) -> PurchaseOrderDetailOut:
    return await service.mark_inbound(order_id)


@router.delete("/{order_id}", status_code=204)
async def delete_purchase_order_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)
