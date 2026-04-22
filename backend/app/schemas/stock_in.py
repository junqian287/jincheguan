import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

StockInOrderStatus = Literal["草稿", "已入库", "已作废"]


class StockInAttachment(BaseModel):
    object_key: str
    access_url: str | None = None
    file_name: str = Field(..., max_length=255)
    content_type: str | None = Field(None, max_length=200)
    file_size: int | None = Field(None, ge=0)


class StockInProductOption(BaseModel):
    sku_id: uuid.UUID
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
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
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
    default_unit_cost: Decimal | None = None
    available: bool = True
    unavailable_reason: str | None = None


class StockInOrderItemInput(BaseModel):
    sku_id: uuid.UUID
    quantity: int = Field(..., gt=0)
    unit_cost: Decimal | None = Field(None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list)
    remark: str | None = Field(None, max_length=200)


class StockInOrderUpsert(BaseModel):
    inbound_at: datetime | None = None
    supplier_name: str | None = Field(None, max_length=100)
    handler_name: str | None = Field(None, max_length=50)
    warehouse_name: str | None = Field(None, max_length=50)
    remark: str | None = Field(None, max_length=500)
    attachments: list[StockInAttachment] = Field(default_factory=list)
    items: list[StockInOrderItemInput] = Field(default_factory=list)


class StockInOrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vehicle_id: uuid.UUID
    sku_id: uuid.UUID
    vehicle_name: str
    brand: str
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
    sku_color: str | None = None
    quantity: int
    unit_cost: Decimal
    line_total: Decimal
    frame_numbers: list[str] = Field(default_factory=list)
    remark: str | None = None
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
    remark: str | None = None
    attachments: list[StockInAttachment] = Field(default_factory=list)
    total_vehicle_types: int
    total_quantity: int
    total_amount: Decimal
    confirmed_at: datetime | None = None
    voided_at: datetime | None = None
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
    month_confirmed_amount: Decimal
