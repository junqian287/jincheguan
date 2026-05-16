import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


VehicleStatusStepKey = Literal[
    "payment",
    "profile",
    "inspection_dispatch",
    "inspection_return",
    "plate_selection",
    "completion",
]
VehicleStatusStepState = Literal["done", "current", "issue", "pending", "skipped"]
VehicleStatusTone = Literal["success", "warning", "danger", "muted"]


class VehicleStatusStepOut(BaseModel):
    key: VehicleStatusStepKey
    label: str
    state: VehicleStatusStepState
    tone: VehicleStatusTone
    summary: str
    detail: str | None = None


class VehicleStatusPaymentContextOut(BaseModel):
    financial_record_id: uuid.UUID | None = None
    financial_record_no: str | None = None
    reference_amount: Decimal
    received_amount: Decimal
    unsettled_amount: Decimal
    status: str


class VehicleStatusProfileContextOut(BaseModel):
    owner_counterparty_id: uuid.UUID | None = None
    owner_name: str | None = None
    phone: str | None = None
    id_card_front_key: str | None = None
    id_card_front_url: str | None = None
    id_card_back_key: str | None = None
    id_card_back_url: str | None = None
    missing_fields: list[str] = Field(default_factory=list)


class VehicleStatusInspectionContextOut(BaseModel):
    needs_inspection: bool
    inspection_status: str
    current_task_id: uuid.UUID | None = None
    latest_task_id: uuid.UUID | None = None
    latest_task_no: str | None = None
    latest_task_status: str | None = None
    scheduled_at: datetime | None = None
    inspection_site_id: uuid.UUID | None = None
    inspector_id: uuid.UUID | None = None
    latest_result: str | None = None
    latest_result_remark: str | None = None


class VehicleStatusPlateContextOut(BaseModel):
    needs_plate: bool
    plate_status: str
    plate_number: str | None = None
    plate_selection_scheduled_at: datetime | None = None
    plate_selection_site_id: uuid.UUID | None = None


class VehicleStatusCompletionContextOut(BaseModel):
    blocking_reasons: list[str] = Field(default_factory=list)


class VehicleStatusRowOut(BaseModel):
    frame_number: str
    vehicle_name: str | None = None
    sku_color: str | None = None
    customer_name: str | None = None
    outbound_order_id: uuid.UUID | None = None
    outbound_order_no: str | None = None
    outbound_at: datetime | None = None
    plate_selection_scheduled_at: datetime | None = None
    plate_selection_site_id: uuid.UUID | None = None
    current_step_key: VehicleStatusStepKey | None = None
    overall_tone: VehicleStatusTone
    steps: list[VehicleStatusStepOut]
    payment: VehicleStatusPaymentContextOut
    profile: VehicleStatusProfileContextOut
    inspection: VehicleStatusInspectionContextOut
    plate: VehicleStatusPlateContextOut
    completion: VehicleStatusCompletionContextOut


class VehicleStatusListResponse(BaseModel):
    total: int
    items: list[VehicleStatusRowOut]


class VehicleOwnerCounterpartyBindIn(BaseModel):
    owner_counterparty_id: uuid.UUID


class VehicleOwnerCounterpartyBindOut(BaseModel):
    frame_number: str
    owner_counterparty_id: uuid.UUID
