import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.application.platform_service import PlatformService
from app.modules.admin.contracts.platform import (
    PlatformAdminPasswordReset,
    PlatformCompanyAssistantKeyOut,
    PlatformCompanyAssistantKeyTest,
    PlatformCompanyAssistantKeyTestOut,
    PlatformCompanyAssistantKeyUpdate,
    PlatformCompanyCreate,
    PlatformCompanyListResponse,
    PlatformCompanyOut,
    PlatformCompanyUpdate,
)
from app.modules.identity.application.auth_service import PlatformAdminDep
from app.shared.db.database import get_db

router = APIRouter(prefix="/platform/companies", tags=["platform"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: PlatformAdminDep) -> PlatformService:
    return PlatformService(db, current_user)


ServiceDep = Annotated[PlatformService, Depends(get_service)]


@router.get("", response_model=PlatformCompanyListResponse)
async def list_companies(
    _: PlatformAdminDep,
    service: ServiceDep,
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> PlatformCompanyListResponse:
    return await service.list_companies(search=search, skip=skip, limit=limit)


@router.post("", response_model=PlatformCompanyOut, status_code=status.HTTP_201_CREATED)
async def create_company(
    data: PlatformCompanyCreate,
    _: PlatformAdminDep,
    service: ServiceDep,
) -> PlatformCompanyOut:
    return await service.create_company(data)


@router.put("/{company_id}", response_model=PlatformCompanyOut)
async def update_company(
    company_id: uuid.UUID,
    data: PlatformCompanyUpdate,
    _: PlatformAdminDep,
    service: ServiceDep,
) -> PlatformCompanyOut:
    return await service.update_company(company_id, data)


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_company(
    company_id: uuid.UUID,
    _: PlatformAdminDep,
    service: ServiceDep,
) -> None:
    await service.delete_company(company_id)


@router.put("/{company_id}/admin-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_company_admin_password(
    company_id: uuid.UUID,
    data: PlatformAdminPasswordReset,
    _: PlatformAdminDep,
    service: ServiceDep,
) -> None:
    await service.reset_admin_password(company_id, data)


@router.get("/{company_id}/assistant-key", response_model=PlatformCompanyAssistantKeyOut)
async def get_company_assistant_key(
    company_id: uuid.UUID,
    _: PlatformAdminDep,
    service: ServiceDep,
) -> PlatformCompanyAssistantKeyOut:
    return await service.get_company_assistant_key(company_id)


@router.post(
    "/{company_id}/assistant-key/test",
    response_model=PlatformCompanyAssistantKeyTestOut,
)
async def test_company_assistant_key(
    company_id: uuid.UUID,
    data: PlatformCompanyAssistantKeyTest,
    _: PlatformAdminDep,
    service: ServiceDep,
) -> PlatformCompanyAssistantKeyTestOut:
    return await service.test_company_assistant_key(company_id, data)


@router.put("/{company_id}/assistant-key", response_model=PlatformCompanyAssistantKeyOut)
async def update_company_assistant_key(
    company_id: uuid.UUID,
    data: PlatformCompanyAssistantKeyUpdate,
    _: PlatformAdminDep,
    service: ServiceDep,
) -> PlatformCompanyAssistantKeyOut:
    return await service.update_company_assistant_key(company_id, data)
