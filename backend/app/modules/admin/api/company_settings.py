from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.admin.contracts.company_settings import (
    CompanySettingsOut,
    CompanySettingsUpdate,
)
from app.modules.admin.application.company_settings_service import CompanySettingsService
from app.modules.identity.application.auth_service import (
    CurrentUserDep,
    ManageBusinessSettingsDep,
)

router = APIRouter(prefix="/company-settings", tags=["company-settings"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: CurrentUserDep) -> CompanySettingsService:
    return CompanySettingsService(db, current_user)


ServiceDep = Annotated[CompanySettingsService, Depends(get_service)]


@router.get("", response_model=CompanySettingsOut)
async def get_company_settings(
    _: ManageBusinessSettingsDep,
    service: ServiceDep,
) -> CompanySettingsOut:
    return await service.get_settings()


@router.put("", response_model=CompanySettingsOut)
async def update_company_settings(
    data: CompanySettingsUpdate,
    _: ManageBusinessSettingsDep,
    service: ServiceDep,
) -> CompanySettingsOut:
    return await service.update_settings(data)
