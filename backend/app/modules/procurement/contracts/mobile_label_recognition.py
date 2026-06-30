import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


MobileLabelRecognitionStatus = Literal[
    "matched",
    "needs_confirm",
    "needs_create",
    "duplicate_frame",
    "invalid_image",
    "no_text",
]


class MobileLabelFields(BaseModel):
    brand: str | None = None
    model_name: str | None = None
    color: str | None = None
    frame_number: str | None = None


class MobileLabelConfidence(BaseModel):
    brand: float | None = Field(None, ge=0, le=1)
    model_name: float | None = Field(None, ge=0, le=1)
    color: float | None = Field(None, ge=0, le=1)
    frame_number: float | None = Field(None, ge=0, le=1)


class MobileLabelProductMatch(BaseModel):
    vehicle_id: uuid.UUID
    sku_id: uuid.UUID
    brand: str
    model_name: str
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
    color: str | None = None
    default_unit_cost: Decimal | None = None


class MobileLabelCreateProductIn(BaseModel):
    brand: str = Field(..., min_length=1, max_length=50)
    model_name: str = Field(..., min_length=1, max_length=100)
    vehicle_category: Literal["两轮车", "三轮车"]
    vehicle_type: Literal["休闲", "三开", "半棚", "全棚"] | None = None
    battery_spec: str | None = Field(None, max_length=50)
    motor_power: int | None = Field(None, ge=0)
    color: str = Field(..., min_length=1, max_length=50)
    cost_price: Decimal | None = Field(None, ge=0)


class MobileLabelRecognizeResult(BaseModel):
    provider: str
    model: str | None
    request_id: str | None = None
    status: MobileLabelRecognitionStatus
    raw_text: str | None = None
    fields: MobileLabelFields = Field(default_factory=MobileLabelFields)
    confidence: MobileLabelConfidence = Field(default_factory=MobileLabelConfidence)
    corrections: list[str] = Field(default_factory=list)
    matched_product: MobileLabelProductMatch | None = None
    candidates: list[MobileLabelProductMatch] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
