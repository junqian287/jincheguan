from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.application.auth_service import (
    ManageSalesAndCounterpartiesDep,
    ManageSalesDep,
)
from app.modules.reporting.application.vehicle_status_service import VehicleStatusService
from app.modules.reporting.contracts.vehicle_status import (
    VehicleOwnerCounterpartyBindIn,
    VehicleOwnerCounterpartyBindOut,
    VehicleStatusListResponse,
    VehicleStatusStepKey,
)
from app.shared.db.database import get_db

router = APIRouter(prefix="/vehicle-status", tags=["vehicle-status"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageSalesDep) -> VehicleStatusService:
    return VehicleStatusService(db, current_user)


ServiceDep = Annotated[VehicleStatusService, Depends(get_service)]


def get_counterparty_service(
    db: DbDep,
    current_user: ManageSalesAndCounterpartiesDep,
) -> VehicleStatusService:
    return VehicleStatusService(db, current_user)


CounterpartyServiceDep = Annotated[VehicleStatusService, Depends(get_counterparty_service)]


@router.get("", response_model=VehicleStatusListResponse)
async def list_vehicle_status(
    service: ServiceDep,
    search: str | None = Query(None),
    step: VehicleStatusStepKey | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> VehicleStatusListResponse:
    return await service.list_vehicle_status(search=search, step=step, skip=skip, limit=limit)


@router.put(
    "/vehicle-units/{frame_number}/owner-counterparty",
    response_model=VehicleOwnerCounterpartyBindOut,
)
async def bind_owner_counterparty(
    frame_number: str,
    payload: VehicleOwnerCounterpartyBindIn,
    service: CounterpartyServiceDep,
) -> VehicleOwnerCounterpartyBindOut:
    return await service.bind_owner_counterparty(frame_number, payload)
