import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.application.vehicle_type_service import VehicleTypeService
from app.modules.catalog.contracts.vehicle_type_definition import (
    VehicleTypeCreate,
    VehicleTypeOrderUpdateItem,
    VehicleTypeOut,
    VehicleTypeUpdate,
)
from app.modules.identity.application.auth_service import ManageInventoryDep, require_any_permission
from app.modules.identity.domain.user import User
from app.shared.db.database import get_db

router = APIRouter(prefix="/vehicle-types", tags=["vehicle-types"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageInventoryDep) -> VehicleTypeService:
    return VehicleTypeService(db, current_user)


ServiceDep = Annotated[VehicleTypeService, Depends(get_service)]
VehicleTypeReadUserDep = Annotated[
    User,
    Depends(
        require_any_permission(
            "inventory.manage",
            "purchase.manage",
            "purchase.submit",
            "purchase.approve",
            "sales.manage",
        )
    ),
]


def get_read_service(db: DbDep, current_user: VehicleTypeReadUserDep) -> VehicleTypeService:
    return VehicleTypeService(db, current_user)


ReadServiceDep = Annotated[VehicleTypeService, Depends(get_read_service)]


@router.get("", response_model=list[VehicleTypeOut])
async def list_vehicle_types(service: ReadServiceDep) -> list[VehicleTypeOut]:
    return await service.list_vehicle_types()


@router.post("", response_model=VehicleTypeOut, status_code=status.HTTP_201_CREATED)
async def create_vehicle_type(
    data: VehicleTypeCreate, service: ServiceDep
) -> VehicleTypeOut:
    return await service.create_vehicle_type(data)


@router.put("/reorder", response_model=list[VehicleTypeOut])
async def reorder_vehicle_types(
    data: list[VehicleTypeOrderUpdateItem], service: ServiceDep
) -> list[VehicleTypeOut]:
    return await service.reorder_vehicle_types(data)


@router.put("/{vehicle_type_id}", response_model=VehicleTypeOut)
async def update_vehicle_type(
    vehicle_type_id: uuid.UUID, data: VehicleTypeUpdate, service: ServiceDep
) -> VehicleTypeOut:
    return await service.update_vehicle_type(vehicle_type_id, data)


@router.delete("/{vehicle_type_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_vehicle_type(vehicle_type_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_vehicle_type(vehicle_type_id)
