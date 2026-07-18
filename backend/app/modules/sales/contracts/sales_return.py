import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SalesReturnOrderStatus = Literal["草稿", "已退货", "已作废"]
SalesBusinessType = Literal["零售", "批发"]
SalesReturnSourceOrderType = Literal["stock_out", "sales_exchange"]


class SalesReturnProductOption(BaseModel):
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
    tracked_stock: int = 0
    available_frame_numbers: list[str] = Field(default_factory=list)
    default_unit_price: Decimal | None = None


class SalesReturnSourceOrderOption(BaseModel):
    class ReturnableItem(BaseModel):
        vehicle_id: uuid.UUID
        sku_id: uuid.UUID
        vehicle_name: str
        sku_color: str | None = None
        label: str
        unit_price: Decimal
        frame_numbers: list[str] = Field(default_factory=list)

    id: uuid.UUID
    order_no: str
    outbound_at: datetime
    total_quantity: int
    total_amount: Decimal
    special_status: str = "无"
    items: list[ReturnableItem] = Field(default_factory=list)


class SalesReturnOrderItemInput(BaseModel):
    sku_id: uuid.UUID
    quantity: int = Field(..., gt=0)
    unit_price: Decimal | None = Field(None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list)
    remark: str | None = Field(None, max_length=200)


class SalesReturnOrderUpsert(BaseModel):
    business_type: SalesBusinessType | None = None
    return_at: datetime | None = None
    source_order_type: SalesReturnSourceOrderType | None = None
    source_order_id: uuid.UUID | None = None
    source_order_no: str | None = Field(None, max_length=30)
    source_stock_out_order_id: uuid.UUID | None = None
    source_stock_out_order_no: str | None = Field(None, max_length=30)
    customer_name: str | None = Field(None, max_length=100)
    handler_name: str | None = Field(None, max_length=50)
    warehouse_name: str | None = Field(None, max_length=50)
    remark: str | None = Field(None, max_length=500)
    items: list[SalesReturnOrderItemInput] = Field(default_factory=list)


class SalesReturnOrderItemOut(BaseModel):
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
    unit_price: Decimal
    line_total: Decimal
    frame_numbers: list[str] = Field(default_factory=list)
    remark: str | None = None
    sort_order: int
    created_at: datetime


class SalesReturnOrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    status: SalesReturnOrderStatus
    business_type: SalesBusinessType = "零售"
    return_at: datetime
    source_order_type: SalesReturnSourceOrderType = "stock_out"
    source_order_id: uuid.UUID | None = None
    source_order_no: str | None = None
    source_stock_out_order_id: uuid.UUID | None = None
    source_stock_out_order_no: str | None = None
    customer_name: str | None = None
    handler_name: str | None = None
    warehouse_name: str
    remark: str | None = None
    total_vehicle_types: int
    total_quantity: int
    total_amount: Decimal
    confirmed_at: datetime | None = None
    voided_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class SalesReturnOrderDetailOut(SalesReturnOrderSummaryOut):
    items: list[SalesReturnOrderItemOut]


class SalesReturnOrderListResponse(BaseModel):
    total: int
    items: list[SalesReturnOrderSummaryOut]


class SalesReturnMetaOut(BaseModel):
    customers: list[str]
    handlers: list[str]
    warehouses: list[str]
    product_options: list[SalesReturnProductOption]
    returnable_orders: list[SalesReturnSourceOrderOption] = Field(default_factory=list)


class SalesReturnStatsOut(BaseModel):
    today_return_count: int
    month_return_quantity: int
    draft_count: int
    month_return_amount: Decimal
