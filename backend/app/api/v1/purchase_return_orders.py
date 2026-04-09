import uuid
from datetime import date, datetime, time, timezone
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.purchase_return import (
    PurchaseReturnMetaOut,
    PurchaseReturnOrderDetailOut,
    PurchaseReturnOrderListResponse,
    PurchaseReturnOrderUpsert,
    PurchaseReturnStatsOut,
)
from app.services.auth_service import CurrentUserDep
from app.services.purchase_return_service import PurchaseReturnService

router = APIRouter(prefix="/purchase-return-orders", tags=["purchase-return-orders"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: CurrentUserDep) -> PurchaseReturnService:
    return PurchaseReturnService(db, current_user)


ServiceDep = Annotated[PurchaseReturnService, Depends(get_service)]


def _to_start_datetime(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _to_end_datetime(value: date | None) -> datetime | None:
    if not value:
        return None
    return datetime.combine(value, time.max, tzinfo=timezone.utc)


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
        start_date=_to_start_datetime(start_date),
        end_date=_to_end_datetime(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=PurchaseReturnStatsOut)
async def get_purchase_return_stats(service: ServiceDep) -> PurchaseReturnStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=PurchaseReturnMetaOut)
async def get_purchase_return_meta(service: ServiceDep) -> PurchaseReturnMetaOut:
    return await service.get_meta()


@router.post("", response_model=PurchaseReturnOrderDetailOut, status_code=201)
async def create_purchase_return_draft(
    data: PurchaseReturnOrderUpsert, service: ServiceDep
) -> PurchaseReturnOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=PurchaseReturnOrderDetailOut, status_code=201)
async def confirm_new_purchase_return_order(
    data: PurchaseReturnOrderUpsert, service: ServiceDep
) -> PurchaseReturnOrderDetailOut:
    return await service.confirm_new(data)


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
    data: PurchaseReturnOrderUpsert | None = Body(default=None),
) -> PurchaseReturnOrderDetailOut:
    return await service.confirm_existing(order_id, data)


@router.delete("/{order_id}", status_code=204)
async def delete_purchase_return_draft(order_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_draft(order_id)


@router.post("/{order_id}/void", response_model=PurchaseReturnOrderDetailOut)
async def void_purchase_return_order(
    order_id: uuid.UUID, service: ServiceDep
) -> PurchaseReturnOrderDetailOut:
    return await service.void_order(order_id)
