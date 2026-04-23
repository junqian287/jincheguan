import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.finance.contracts.account import (
    AccountAdjustInput,
    AccountListResponse,
    AccountOut,
    AccountStatsOut,
    AccountTransactionListResponse,
    AccountUpsert,
)
from app.modules.finance.application.account_service import AccountService
from app.modules.identity.application.auth_service import ManageAccountsDep

router = APIRouter(prefix="/accounts", tags=["accounts"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageAccountsDep) -> AccountService:
    return AccountService(db, current_user)


ServiceDep = Annotated[AccountService, Depends(get_service)]


@router.get("", response_model=AccountListResponse)
async def list_accounts(
    service: ServiceDep,
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> AccountListResponse:
    return await service.list_accounts(search=search, skip=skip, limit=limit)


@router.get("/stats", response_model=AccountStatsOut)
async def get_account_stats(service: ServiceDep) -> AccountStatsOut:
    return await service.get_stats()


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(data: AccountUpsert, service: ServiceDep) -> AccountOut:
    return await service.create_account(data)


@router.put("/{account_id}", response_model=AccountOut)
async def update_account(
    account_id: uuid.UUID, data: AccountUpsert, service: ServiceDep
) -> AccountOut:
    return await service.update_account(account_id, data)


@router.post("/{account_id}/adjust", response_model=AccountOut)
async def adjust_account_balance(
    account_id: uuid.UUID, data: AccountAdjustInput, service: ServiceDep
) -> AccountOut:
    return await service.adjust_balance(account_id, data)


@router.get("/{account_id}/transactions", response_model=AccountTransactionListResponse)
async def list_account_transactions(
    account_id: uuid.UUID,
    service: ServiceDep,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> AccountTransactionListResponse:
    return await service.list_transactions(account_id, skip=skip, limit=limit)
