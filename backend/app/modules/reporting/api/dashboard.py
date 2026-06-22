from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.reporting.contracts.dashboard import DashboardOverviewOut
from app.modules.identity.application.auth_service import ManageFinanceDep
from app.modules.reporting.application.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageFinanceDep) -> DashboardService:
    return DashboardService(db, current_user)


ServiceDep = Annotated[DashboardService, Depends(get_service)]


@router.get("", response_model=DashboardOverviewOut)
async def get_dashboard_overview(service: ServiceDep) -> DashboardOverviewOut:
    return await service.get_overview()
