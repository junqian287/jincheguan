import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InspectionPendingVehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    frame_number: str
    vehicle_name: str | None = None
    sku_color: str | None = None
    customer_name: str | None = None
    outbound_order_no: str | None = None
    needs_plate: bool
    needs_inspection: bool
    inspection_status: str
    plate_status: str
    outbound_at: datetime | None = None


class VehicleInspectionTaskItemResultIn(BaseModel):
    frame_number: str = Field(..., max_length=30)
    result: str = Field(..., description="passed 或 failed")
    result_remark: str | None = Field(None, max_length=500)


class VehicleInspectionTaskCreate(BaseModel):
    frame_numbers: list[str] = Field(..., min_length=1)
    inspection_site_id: uuid.UUID
    inspector_id: uuid.UUID
    scheduled_at: datetime | None = None
    remark: str | None = Field(None, max_length=500)


class VehicleInspectionTaskItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    frame_number: str
    result: str
    result_remark: str | None = None
    result_reverted_at: datetime | None = None


class VehicleInspectionTaskSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_no: str
    inspection_site_id: uuid.UUID
    inspector_id: uuid.UUID
    scheduled_at: datetime | None = None
    status: str
    remark: str | None = None
    created_at: datetime
    updated_at: datetime


class VehicleInspectionTaskDetailOut(VehicleInspectionTaskSummaryOut):
    items: list[VehicleInspectionTaskItemOut]


class VehicleInspectionTaskListResponse(BaseModel):
    total: int
    items: list[VehicleInspectionTaskSummaryOut]


class InspectionPendingListResponse(BaseModel):
    total: int
    items: list[InspectionPendingVehicleOut]


class VehicleInspectionTaskResultsIn(BaseModel):
    items: list[VehicleInspectionTaskItemResultIn] = Field(..., min_length=1)


class PlateVehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    frame_number: str
    vehicle_name: str | None = None
    sku_color: str | None = None
    customer_name: str | None = None
    outbound_order_no: str | None = None
    plate_status: str
    plate_number: str | None = None
    plate_selection_scheduled_at: datetime | None = None
    plate_selection_site_id: uuid.UUID | None = None
    inspection_status: str
    needs_inspection: bool


class PlateVehicleListResponse(BaseModel):
    total: int
    items: list[PlateVehicleOut]


class PlateRecordIn(BaseModel):
    plate_number: str = Field(..., min_length=1, max_length=20)


class PlateSelectionScheduleIn(BaseModel):
    scheduled_at: datetime | None = None
    inspection_site_id: uuid.UUID | None = None
