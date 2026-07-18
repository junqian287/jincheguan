import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PurchaseExchangeOrderStatus = Literal["草稿", "已完成", "已作废"]


class PurchaseExchangeProductOption(BaseModel):
    sku_id: uuid.UUID
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str
    color: str | None = None
    current_stock: int


class PurchaseExchangeVehicleOption(BaseModel):
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str


class PurchaseExchangeSourceStockInOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    inbound_at: datetime
    supplier_name: str | None = None
    warehouse_name: str
    total_quantity: int
    total_amount: Decimal | None = None


class PurchaseExchangeSourceItemOut(PurchaseExchangeProductOption):
    source_quantity: int
    available_quantity: int
    unit_cost: Decimal | None = None
    available_frame_numbers: list[str] = Field(default_factory=list)


class PurchaseExchangeSourceDetailOut(PurchaseExchangeSourceStockInOrderOut):
    items: list[PurchaseExchangeSourceItemOut]


class PurchaseExchangeOrderItemInput(BaseModel):
    from_sku_id: uuid.UUID
    to_sku_id: uuid.UUID
    quantity: int = Field(..., gt=0)
    frame_numbers: list[str] = Field(default_factory=list)
    to_frame_numbers: list[str] = Field(default_factory=list)
    difference_amount: Decimal = Field(default=Decimal("0"))
    remark: str | None = Field(None, max_length=200)


class PurchaseExchangeOrderUpsert(BaseModel):
    exchange_at: datetime | None = None
    supplier_name: str | None = Field(None, max_length=100)
    source_stock_in_order_id: uuid.UUID | None = None
    source_stock_in_order_no: str | None = Field(None, max_length=30)
    handler_name: str | None = Field(None, max_length=50)
    warehouse_name: str | None = Field(None, max_length=50)
    remark: str | None = Field(None, max_length=500)
    items: list[PurchaseExchangeOrderItemInput] = Field(default_factory=list)


class PurchaseExchangeOrderItemOut(BaseModel):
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


class PurchaseExchangeOrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    status: PurchaseExchangeOrderStatus
    exchange_at: datetime
    supplier_name: str | None = None
    source_stock_in_order_id: uuid.UUID | None = None
    source_stock_in_order_no: str | None = None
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


class PurchaseExchangeOrderDetailOut(PurchaseExchangeOrderSummaryOut):
    items: list[PurchaseExchangeOrderItemOut]


class PurchaseExchangeOrderListResponse(BaseModel):
    total: int
    items: list[PurchaseExchangeOrderSummaryOut]


class PurchaseExchangeMetaOut(BaseModel):
    suppliers: list[str]
    handlers: list[str]
    warehouses: list[str]
    product_options: list[PurchaseExchangeProductOption]


class PurchaseExchangeStatsOut(BaseModel):
    today_exchange_count: int
    month_exchange_quantity: int
    draft_count: int
    month_difference_amount: Decimal
