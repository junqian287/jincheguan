import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.application.brand_service import BrandService
from app.modules.catalog.contracts.brand import (
    BrandCreate,
    BrandOut,
    BrandStatusFilter,
    BrandUpdate,
)
from app.modules.identity.application.auth_service import ManageInventoryDep
from app.shared.db.database import get_db

router = APIRouter(prefix="/brands", tags=["brands"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageInventoryDep) -> BrandService:
    return BrandService(db, current_user)


ServiceDep = Annotated[BrandService, Depends(get_service)]


@router.get("", response_model=list[BrandOut])
async def list_brands(
    service: ServiceDep,
    status: BrandStatusFilter = Query("启用"),
    search: str | None = Query(None),
) -> list[BrandOut]:
    return await service.list_brands(status=status, search=search)


@router.post("", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
async def create_brand(data: BrandCreate, service: ServiceDep) -> BrandOut:
    return await service.create_brand(data)


@router.put("/{brand_id}", response_model=BrandOut)
async def update_brand(
    brand_id: uuid.UUID, data: BrandUpdate, service: ServiceDep
) -> BrandOut:
    return await service.update_brand(brand_id, data)


@router.delete("/{brand_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brand(brand_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_brand(brand_id)
