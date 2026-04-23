import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.partners.contracts.counterparty import (
    CounterpartyCreate,
    CounterpartyListResponse,
    CounterpartyOut,
    CounterpartyUpdate,
)
from app.modules.identity.application.auth_service import ManageCounterpartiesDep
from app.modules.partners.application.counterparty_service import CounterpartyService

router = APIRouter(prefix="/counterparties", tags=["counterparties"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageCounterpartiesDep) -> CounterpartyService:
    return CounterpartyService(db, current_user)


ServiceDep = Annotated[CounterpartyService, Depends(get_service)]


@router.get("", response_model=CounterpartyListResponse)
async def list_counterparties(
    service: ServiceDep,
    role: str | None = Query(None),
    status: str | None = Query(None),
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> CounterpartyListResponse:
    return await service.list_counterparties(
        role=role,
        status=status,
        search=search,
        skip=skip,
        limit=limit,
    )


@router.get("/{counterparty_id}", response_model=CounterpartyOut)
async def get_counterparty(counterparty_id: uuid.UUID, service: ServiceDep) -> CounterpartyOut:
    return await service.get_counterparty(counterparty_id)


@router.post("", response_model=CounterpartyOut, status_code=201)
async def create_counterparty(data: CounterpartyCreate, service: ServiceDep) -> CounterpartyOut:
    return await service.create_counterparty(data)


@router.put("/{counterparty_id}", response_model=CounterpartyOut)
async def update_counterparty(
    counterparty_id: uuid.UUID,
    data: CounterpartyUpdate,
    service: ServiceDep,
) -> CounterpartyOut:
    return await service.update_counterparty(counterparty_id, data)


@router.delete("/{counterparty_id}", status_code=204)
async def delete_counterparty(counterparty_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_counterparty(counterparty_id)
