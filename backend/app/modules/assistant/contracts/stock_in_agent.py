from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field

from app.modules.procurement.contracts.stock_in import StockInOrderUpsert


AssistantStockInRowStatus = Literal[
    "matched",
    "extraction_failed",
    "vehicle_not_found",
    "vehicle_ambiguous",
    "color_not_found",
    "duplicate_frame",
    "invalid_frame",
    "needs_review",
]

AssistantAutoStockInStatus = Literal[
    "completed",
    "draft_created",
    "waiting_for_vehicle_info",
    "waiting_for_supplier",
    "waiting_for_unit_cost",
    "waiting_for_confirmation",
    "failed",
]


class AssistantVehicleCreatePrefill(BaseModel):
    brand: str | None = None
    model_name: str | None = None
    color: str | None = None
    product_type: str = "整车"
    vehicle_category: str | None = None
    vehicle_type: str | None = None
    cost_price: Decimal | None = None


class AssistantStockInCandidate(BaseModel):
    vehicle_id: uuid.UUID
    brand: str
    model_name: str
    colors: list[str] = Field(default_factory=list)


class AssistantStockInPreparedRow(BaseModel):
    file_name: str
    status: AssistantStockInRowStatus
    raw_frame_number: str | None = None
    frame_number: str | None = None
    model_name: str | None = None
    color: str | None = None
    label_date: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=100)
    vehicle_id: uuid.UUID | None = None
    sku_id: uuid.UUID | None = None
    brand: str | None = None
    vehicle_category: str | None = None
    system_model_name: str | None = None
    system_color: str | None = None
    unit_cost: Decimal | None = None
    duplicate_order_no: str | None = None
    warnings: list[str] = Field(default_factory=list)
    candidates: list[AssistantStockInCandidate] = Field(default_factory=list)
    create_vehicle_prefill: AssistantVehicleCreatePrefill | None = None


class AssistantStockInPrepareOut(BaseModel):
    message: str
    rows: list[AssistantStockInPreparedRow]
    draft_payload: StockInOrderUpsert
    matched_count: int
    issue_count: int
    can_create_draft: bool
    can_confirm: bool


class AssistantAutoStockInRecord(BaseModel):
    model_name: str
    color: str | None = None
    frame_number: str
    unit_cost: Decimal


class AssistantAutoStockInIssue(BaseModel):
    file_name: str
    reason: str
    model_name: str | None = None
    color: str | None = None
    frame_number: str | None = None


class AssistantAutoStockInOut(BaseModel):
    status: AssistantAutoStockInStatus
    message: str
    order_id: uuid.UUID | None = None
    order_no: str | None = None
    records: list[AssistantAutoStockInRecord] = Field(default_factory=list)
    issues: list[AssistantAutoStockInIssue] = Field(default_factory=list)
