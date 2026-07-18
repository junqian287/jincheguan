import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SalesExchangeOrderStatus = Literal["草稿", "已完成", "已作废"]
SalesBusinessType = Literal["零售", "批发"]


class SalesExchangeProductOption(BaseModel):
    sku_id: uuid.UUID
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str
    color: str | None = None
    current_stock: int
    available_frame_numbers: list[str] = Field(default_factory=list)


class SalesExchangeVehicleOption(BaseModel):
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str


class SalesExchangeFrameOptionsOut(BaseModel):
    sku_id: uuid.UUID
    available_frame_numbers: list[str] = Field(default_factory=list)


class SalesExchangeOrderItemInput(BaseModel):
    from_sku_id: uuid.UUID
    to_sku_id: uuid.UUID
    quantity: int = Field(..., gt=0)
    frame_numbers: list[str] = Field(default_factory=list)
    to_frame_numbers: list[str] = Field(default_factory=list)
    difference_amount: Decimal = Field(default=Decimal("0"))
    remark: str | None = Field(None, max_length=200)


class SalesExchangeOrderUpsert(BaseModel):
    business_type: SalesBusinessType | None = None
    exchange_at: datetime | None = None
    source_stock_out_order_id: uuid.UUID | None = None
    source_stock_out_order_no: str | None = Field(None, max_length=30)
    customer_name: str | None = Field(None, max_length=100)
    handler_name: str | None = Field(None, max_length=50)
    warehouse_name: str | None = Field(None, max_length=50)
    remark: str | None = Field(None, max_length=500)
    items: list[SalesExchangeOrderItemInput] = Field(default_factory=list)


class SalesExchangeOrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_vehicle_id: uuid.UUID
    from_sku_id: uuid.UUID
    from_vehicle_name: str
    from_sku_color: str | None = None
    to_vehicle_id: uuid.UUID
    to_sku_id: uuid.UUID
    to_vehicle_name: str
    to_sku_color: str | None = None
    quantity: int
    frame_numbers: list[str] = Field(default_factory=list)
    to_frame_numbers: list[str] = Field(default_factory=list)
    difference_amount: Decimal
    remark: str | None = None
    sort_order: int
    created_at: datetime


class SalesExchangeOrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    status: SalesExchangeOrderStatus
    business_type: SalesBusinessType = "零售"
    exchange_at: datetime
    source_stock_out_order_id: uuid.UUID | None = None
    source_stock_out_order_no: str | None = None
    customer_name: str | None = None
    handler_name: str | None = None
    warehouse_name: str
    remark: str | None = None
    total_items: int
    total_quantity: int
    total_difference_amount: Decimal
    confirmed_at: datetime | None = None
    voided_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class SalesExchangeOrderDetailOut(SalesExchangeOrderSummaryOut):
    items: list[SalesExchangeOrderItemOut]


class SalesExchangeOrderListResponse(BaseModel):
    total: int
    items: list[SalesExchangeOrderSummaryOut]


class SalesExchangeMetaOut(BaseModel):
    customers: list[str]
    handlers: list[str]
    warehouses: list[str]
    product_options: list[SalesExchangeProductOption]


class SalesExchangeStatsOut(BaseModel):
    today_exchange_count: int
    month_exchange_quantity: int
    draft_count: int
    month_difference_amount: Decimal
