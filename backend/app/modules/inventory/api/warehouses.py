import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.inventory.contracts.warehouse import (
    WarehouseListResponse,
    WarehouseOut,
    WarehouseUpsert,
)
from app.modules.identity.application.auth_service import CurrentUserDep, ManageWarehousesDep
from app.modules.inventory.application.warehouse_service import WarehouseService

router = APIRouter(prefix="/warehouses", tags=["warehouses"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: CurrentUserDep) -> WarehouseService:
    return WarehouseService(db, current_user)


ServiceDep = Annotated[WarehouseService, Depends(get_service)]


@router.get("", response_model=WarehouseListResponse)
async def list_warehouses(
    service: ServiceDep,
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> WarehouseListResponse:
    return await service.list_warehouses(search=search, skip=skip, limit=limit)


@router.post("", response_model=WarehouseOut, status_code=status.HTTP_201_CREATED)
async def create_warehouse(
    data: WarehouseUpsert,
    _: ManageWarehousesDep,
    service: ServiceDep,
) -> WarehouseOut:
    return await service.create_warehouse(data)


@router.put("/{warehouse_id}", response_model=WarehouseOut)
async def update_warehouse(
    warehouse_id: uuid.UUID,
    data: WarehouseUpsert,
    _: ManageWarehousesDep,
    service: ServiceDep,
) -> WarehouseOut:
    return await service.update_warehouse(warehouse_id, data)


@router.delete("/{warehouse_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_warehouse(
    warehouse_id: uuid.UUID,
    _: ManageWarehousesDep,
    service: ServiceDep,
) -> Response:
    await service.delete_warehouse(warehouse_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
