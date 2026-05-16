import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.application.auth_service import ManageInspectionDep
from app.modules.inspection.application.inspection_service import InspectionService
from app.modules.inspection.contracts.inspection import (
    InspectionPendingListResponse,
    PlateRecordIn,
    PlateSelectionScheduleIn,
    PlateVehicleListResponse,
    PlateVehicleOut,
    VehicleInspectionTaskCreate,
    VehicleInspectionTaskDetailOut,
    VehicleInspectionTaskListResponse,
    VehicleInspectionTaskResultsIn,
)
from app.shared.db.database import get_db

router = APIRouter(prefix="/inspection", tags=["inspection"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageInspectionDep) -> InspectionService:
    return InspectionService(db, current_user)


ServiceDep = Annotated[InspectionService, Depends(get_service)]


@router.get("/pending-vehicles", response_model=InspectionPendingListResponse)
async def list_pending_vehicles(
    service: ServiceDep,
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> InspectionPendingListResponse:
    return await service.list_pending_vehicles(search=search, skip=skip, limit=limit)


@router.get("/tasks", response_model=VehicleInspectionTaskListResponse)
async def list_tasks(
    service: ServiceDep,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> VehicleInspectionTaskListResponse:
    return await service.list_tasks(skip=skip, limit=limit)


@router.get("/tasks/{task_id}", response_model=VehicleInspectionTaskDetailOut)
async def get_task(
    task_id: uuid.UUID,
    service: ServiceDep,
) -> VehicleInspectionTaskDetailOut:
    return await service.get_task(task_id)


@router.post("/tasks", response_model=VehicleInspectionTaskDetailOut)
async def create_task(
    payload: VehicleInspectionTaskCreate,
    service: ServiceDep,
) -> VehicleInspectionTaskDetailOut:
    return await service.create_task(payload)


@router.post("/tasks/{task_id}/results", response_model=VehicleInspectionTaskDetailOut)
async def submit_task_results(
    task_id: uuid.UUID,
    payload: VehicleInspectionTaskResultsIn,
    service: ServiceDep,
) -> VehicleInspectionTaskDetailOut:
    return await service.submit_task_results(task_id, payload)


@router.get("/plate-vehicles", response_model=PlateVehicleListResponse)
async def list_plate_vehicles(
    service: ServiceDep,
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> PlateVehicleListResponse:
    return await service.list_plate_vehicles(search=search, skip=skip, limit=limit)


@router.post(
    "/vehicle-units/{frame_number}/number-picked",
    response_model=PlateVehicleOut,
)
async def mark_number_picked(
    frame_number: str,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.mark_number_picked(frame_number)


@router.put(
    "/vehicle-units/{frame_number}/plate-selection-schedule",
    response_model=PlateVehicleOut,
)
async def update_plate_selection_schedule(
    frame_number: str,
    payload: PlateSelectionScheduleIn,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.update_plate_selection_schedule(frame_number, payload)


@router.post(
    "/vehicle-units/{frame_number}/cancel-current-inspection",
    response_model=PlateVehicleOut,
)
async def cancel_current_inspection(
    frame_number: str,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.cancel_current_inspection(frame_number)


@router.post(
    "/vehicle-units/{frame_number}/revert-inspection-result",
    response_model=PlateVehicleOut,
)
async def revert_inspection_result(
    frame_number: str,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.revert_inspection_result(frame_number)


@router.post(
    "/vehicle-units/{frame_number}/plate",
    response_model=PlateVehicleOut,
)
async def record_plate_number(
    frame_number: str,
    payload: PlateRecordIn,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.record_plate_number(frame_number, payload)


@router.post(
    "/vehicle-units/{frame_number}/revert-number-picked",
    response_model=PlateVehicleOut,
)
async def revert_number_picked(
    frame_number: str,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.revert_number_picked(frame_number)


@router.post(
    "/vehicle-units/{frame_number}/revert-plate",
    response_model=PlateVehicleOut,
)
async def revert_plate_number(
    frame_number: str,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.revert_plate_number(frame_number)


@router.post(
    "/vehicle-units/{frame_number}/ship-plate",
    response_model=PlateVehicleOut,
)
async def mark_plate_shipped(
    frame_number: str,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.mark_plate_shipped(frame_number)


@router.post(
    "/vehicle-units/{frame_number}/revert-plate-shipment",
    response_model=PlateVehicleOut,
)
async def revert_plate_shipment(
    frame_number: str,
    service: ServiceDep,
) -> PlateVehicleOut:
    return await service.revert_plate_shipment(frame_number)
