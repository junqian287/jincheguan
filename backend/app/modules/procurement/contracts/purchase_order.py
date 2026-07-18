import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PurchaseOrderStatus = Literal["草稿", "已下单", "已入库", "已作废"]
ProductType = Literal["整车", "电池", "配件"]


class PurchaseOrderProductOption(BaseModel):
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


class PurchaseOrderVehicleOption(BaseModel):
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


class PurchaseOrderItemInput(BaseModel):
    sku_id: uuid.UUID
    quantity: int = Field(..., gt=0)
    unit_cost: Decimal | None = Field(None, ge=0)
    line_total: Decimal | None = Field(None, ge=0)
    remark: str | None = Field(None, max_length=200)


class PurchaseOrderUpsert(BaseModel):
    ordered_at: datetime | None = None
    supplier_name: str | None = Field(None, max_length=100)
    handler_name: str | None = Field(None, max_length=50)
    remark: str | None = Field(None, max_length=500)
    total_amount: Decimal | None = Field(None, ge=0)
    items: list[PurchaseOrderItemInput] = Field(default_factory=list)


class PurchaseOrderItemOut(BaseModel):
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
    unit_cost: Decimal
    line_total: Decimal
    remark: str | None = None
    sort_order: int
    created_at: datetime


class PurchaseOrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    status: PurchaseOrderStatus
    ordered_at: datetime
    supplier_name: str | None = None
    handler_name: str | None = None
    remark: str | None = None
    total_vehicle_types: int
    total_quantity: int
    total_amount: Decimal
    confirmed_at: datetime | None = None
    inbound_at: datetime | None = None
    voided_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PurchaseOrderDetailOut(PurchaseOrderSummaryOut):
    items: list[PurchaseOrderItemOut]


class PurchaseOrderListResponse(BaseModel):
    total: int
    items: list[PurchaseOrderSummaryOut]


class PurchaseOrderMetaOut(BaseModel):
    suppliers: list[str]
    handlers: list[str]
    product_options: list[PurchaseOrderProductOption]


class PurchaseOrderStatsOut(BaseModel):
    today_order_count: int
    month_order_quantity: int
    draft_count: int
    month_order_amount: Decimal
