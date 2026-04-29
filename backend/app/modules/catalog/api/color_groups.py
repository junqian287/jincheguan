import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.application.color_group_service import ColorGroupService
from app.modules.catalog.contracts.color_group import ColorGroupOut, ColorGroupUpsert
from app.modules.identity.application.auth_service import ManageInventoryDep
from app.shared.db.database import get_db

router = APIRouter(prefix="/color-groups", tags=["color-groups"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageInventoryDep) -> ColorGroupService:
    return ColorGroupService(db, current_user)


ServiceDep = Annotated[ColorGroupService, Depends(get_service)]


@router.get("", response_model=list[ColorGroupOut])
async def list_color_groups(
    service: ServiceDep,
    brand: str | None = Query(None, description="品牌，留空表示全部颜色组"),
) -> list[ColorGroupOut]:
    return await service.list_color_groups(brand=brand)


@router.post("", response_model=ColorGroupOut, status_code=status.HTTP_201_CREATED)
async def create_color_group(
    data: ColorGroupUpsert, service: ServiceDep
) -> ColorGroupOut:
    return await service.create_color_group(data)


@router.put("/{group_id}", response_model=ColorGroupOut)
async def update_color_group(
    group_id: uuid.UUID,
    data: ColorGroupUpsert,
    service: ServiceDep,
) -> ColorGroupOut:
    return await service.update_color_group(group_id, data)


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_color_group(group_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_color_group(group_id)
