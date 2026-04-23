from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.admin.contracts.navigation import (
    NavigationItemOrderItem,
    NavigationItemOrderUpdateItem,
)
from app.modules.admin.application.navigation_service import NavigationService
from app.modules.identity.application.auth_service import CurrentUserDep

router = APIRouter(prefix="/navigation-items", tags=["navigation-items"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: CurrentUserDep) -> NavigationService:
    return NavigationService(db, current_user)


ServiceDep = Annotated[NavigationService, Depends(get_service)]


@router.get("", response_model=list[NavigationItemOrderItem])
async def list_navigation_items(service: ServiceDep) -> list[NavigationItemOrderItem]:
    return await service.list_navigation_orders()


@router.put("", response_model=list[NavigationItemOrderItem])
async def update_navigation_items(
    data: list[NavigationItemOrderUpdateItem],
    service: ServiceDep,
) -> list[NavigationItemOrderItem]:
    try:
        return await service.update_navigation_orders(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
