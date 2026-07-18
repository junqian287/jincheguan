import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

StockInOrderStatus = Literal["草稿", "待审核", "已驳回", "已入库", "已作废"]
ProductType = Literal["整车", "电池", "配件"]


class StockInProductOption(BaseModel):
    sku_id: uuid.UUID
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str
    product_type: ProductType
    requires_frame_tracking: bool
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
    compatible_model: str | None = None
    color: str | None = None
    current_stock: int
    default_unit_cost: Decimal | None = None
    available: bool = True
    unavailable_reason: str | None = None


class StockInVehicleOption(BaseModel):
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str
    product_type: ProductType
    requires_frame_tracking: bool
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
    compatible_model: str | None = None
    default_unit_cost: Decimal | None = None
    available: bool = True
    unavailable_reason: str | None = None


class StockInOrderItemInput(BaseModel):
    sku_id: uuid.UUID
    quantity: int = Field(..., gt=0)
    unit_cost: Decimal | None = Field(None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list)


class StockInOrderUpsert(BaseModel):
    inbound_at: datetime | None = None
    supplier_name: str | None = Field(None, max_length=100)
    handler_name: str | None = Field(None, max_length=50)
    warehouse_name: str | None = Field(None, max_length=50)
    items: list[StockInOrderItemInput] = Field(default_factory=list)


class StockInOrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vehicle_id: uuid.UUID
    sku_id: uuid.UUID
    vehicle_name: str
    brand: str
    product_type: ProductType
    requires_frame_tracking: bool
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
    sku_color: str | None = None
    quantity: int
    unit_cost: Decimal | None = None
    line_total: Decimal | None = None
    frame_numbers: list[str] = Field(default_factory=list)
    sort_order: int
    created_at: datetime


class StockInOrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    status: StockInOrderStatus
    inbound_at: datetime
    supplier_name: str | None = None
    handler_name: str | None = None
    warehouse_name: str
    total_vehicle_types: int
    total_quantity: int
    total_amount: Decimal | None = None
    confirmed_at: datetime | None = None
    voided_at: datetime | None = None
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    reviewer_name: str | None = None
    reject_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class StockInOrderDetailOut(StockInOrderSummaryOut):
    items: list[StockInOrderItemOut]


class StockInOrderListResponse(BaseModel):
    total: int
    items: list[StockInOrderSummaryOut]


class StockInMetaOut(BaseModel):
    suppliers: list[str]
    handlers: list[str]
    warehouses: list[str]
    product_options: list[StockInProductOption]


class StockInStatsOut(BaseModel):
    today_confirmed_count: int
    month_confirmed_quantity: int
    draft_count: int
    pending_approval_count: int
    month_confirmed_amount: Decimal | None = None


class StockInRejectIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=200)
