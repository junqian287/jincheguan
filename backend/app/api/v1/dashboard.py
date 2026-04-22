from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.dashboard import DashboardOverviewOut
from app.services.auth_service import CurrentUserDep
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: CurrentUserDep) -> DashboardService:
    return DashboardService(db, current_user)


ServiceDep = Annotated[DashboardService, Depends(get_service)]


@router.get("", response_model=DashboardOverviewOut)
async def get_dashboard_overview(service: ServiceDep) -> DashboardOverviewOut:
    return await service.get_overview()
