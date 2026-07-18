import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PurchaseReturnOrderStatus = Literal["草稿", "已退货", "已作废"]


class PurchaseReturnProductOption(BaseModel):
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


class PurchaseReturnVehicleOption(BaseModel):
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
    default_unit_cost: Decimal | None = None


class PurchaseReturnSourceStockInOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    inbound_at: datetime
    supplier_name: str | None = None
    warehouse_name: str
    total_quantity: int
    total_amount: Decimal | None = None


class PurchaseReturnSourceItemOut(PurchaseReturnProductOption):
    source_quantity: int
    available_quantity: int
    unit_cost: Decimal | None = None
    available_frame_numbers: list[str] = Field(default_factory=list)


class PurchaseReturnSourceDetailOut(PurchaseReturnSourceStockInOrderOut):
    items: list[PurchaseReturnSourceItemOut]


class PurchaseReturnOrderItemInput(BaseModel):
    sku_id: uuid.UUID
    quantity: int = Field(..., gt=0)
    unit_cost: Decimal | None = Field(None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list)
    remark: str | None = Field(None, max_length=200)


class PurchaseReturnOrderUpsert(BaseModel):
    return_at: datetime | None = None
    supplier_name: str | None = Field(None, max_length=100)
    source_stock_in_order_id: uuid.UUID | None = None
    source_stock_in_order_no: str | None = Field(None, max_length=30)
    handler_name: str | None = Field(None, max_length=50)
    warehouse_name: str | None = Field(None, max_length=50)
    remark: str | None = Field(None, max_length=500)
    items: list[PurchaseReturnOrderItemInput] = Field(default_factory=list)


class PurchaseReturnOrderItemOut(BaseModel):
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


class PurchaseReturnOrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    status: PurchaseReturnOrderStatus
    return_at: datetime
    supplier_name: str | None = None
    source_stock_in_order_id: uuid.UUID | None = None
    source_stock_in_order_no: str | None = None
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


class PurchaseReturnOrderDetailOut(PurchaseReturnOrderSummaryOut):
    items: list[PurchaseReturnOrderItemOut]


class PurchaseReturnOrderListResponse(BaseModel):
    total: int
    items: list[PurchaseReturnOrderSummaryOut]


class PurchaseReturnMetaOut(BaseModel):
    suppliers: list[str]
    handlers: list[str]
    warehouses: list[str]
    product_options: list[PurchaseReturnProductOption]


class PurchaseReturnStatsOut(BaseModel):
    today_return_count: int
    month_return_quantity: int
    draft_count: int
    month_return_amount: Decimal
