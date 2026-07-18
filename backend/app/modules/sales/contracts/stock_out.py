import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

StockOutOrderStatus = Literal["草稿", "已出库", "已作废"]
StockOutType = Literal["批发", "零售", "其他"]
StockOutSpecialStatus = Literal["无", "部分退货", "已退货", "部分换货", "已换货", "部分退换", "已退换"]
StockOutFrameAfterSalesStatus = Literal["可退", "已退", "已换", "换后已退"]
PlateHandlingType = Literal["none", "agency", "self"]


class StockOutAccountOption(BaseModel):
    id: uuid.UUID
    name: str
    account_type: str
    balance: Decimal


class StockOutProductOption(BaseModel):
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
    available: bool = True
    unavailable_reason: str | None = None


class StockOutVehicleOption(BaseModel):
    vehicle_id: uuid.UUID
    label: str
    brand: str
    model_name: str
    vehicle_category: str
    vehicle_type: str | None = None
    battery_spec: str | None = None
    default_unit_price: Decimal | None = None
    available: bool = True
    unavailable_reason: str | None = None


class StockOutFrameOptionsOut(BaseModel):
    sku_id: uuid.UUID
    available_frame_numbers: list[str] = Field(default_factory=list)


class VehicleUnitOutboundFlags(BaseModel):
    """与 frame_numbers 按下标对齐的单车上牌办理标记。"""

    needs_plate: bool = False
    needs_inspection: bool = False
    owner_counterparty_id: uuid.UUID | None = None
    plate_handling_type: PlateHandlingType = "none"

    @model_validator(mode="after")
    def _normalize_plate_handling_type(self) -> "VehicleUnitOutboundFlags":
        if self.plate_handling_type == "self":
            self.needs_plate = False
            self.needs_inspection = False
        elif self.plate_handling_type == "agency" and not (self.needs_plate or self.needs_inspection):
            self.needs_plate = True
            self.needs_inspection = True
        elif self.plate_handling_type == "none" and (self.needs_plate or self.needs_inspection):
            self.plate_handling_type = "agency"
        return self


class StockOutOrderItemInput(BaseModel):
    sku_id: uuid.UUID
    quantity: int = Field(..., gt=0)
    unit_price: Decimal | None = Field(None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list)
    vehicle_unit_inputs: list[VehicleUnitOutboundFlags] = Field(default_factory=list)
    remark: str | None = Field(None, max_length=200)


class StockOutFrameAfterSalesOut(BaseModel):
    frame_number: str
    status: StockOutFrameAfterSalesStatus
    sales_return_order_id: uuid.UUID | None = None
    sales_return_order_no: str | None = None
    sales_exchange_order_id: uuid.UUID | None = None
    sales_exchange_order_no: str | None = None
    replacement_frame_number: str | None = None


class StockOutOrderUpsert(BaseModel):
    outbound_type: StockOutType = "批发"
    outbound_at: datetime | None = None
    customer_name: str | None = Field(None, max_length=100)
    account_id: uuid.UUID | None = None
    account_name: str | None = Field(None, max_length=50)
    handler_name: str | None = Field(None, max_length=50)
    warehouse_name: str | None = Field(None, max_length=50)
    remark: str | None = Field(None, max_length=500)
    total_amount: Decimal | None = Field(None, ge=0)
    received_amount: Decimal | None = Field(None, ge=0)
    items: list[StockOutOrderItemInput] = Field(default_factory=list)


class StockOutOrderItemOut(BaseModel):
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
    frame_after_sales: list[StockOutFrameAfterSalesOut] = Field(default_factory=list)
    vehicle_unit_inputs: list[VehicleUnitOutboundFlags] = Field(default_factory=list)
    remark: str | None = None
    sort_order: int
    created_at: datetime

    @field_validator("vehicle_unit_inputs", mode="before")
    @classmethod
    def _coerce_vehicle_unit_inputs(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [
                VehicleUnitOutboundFlags.model_validate(item) if isinstance(item, dict) else item
                for item in value
            ]
        return value


class StockOutOrderSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_no: str
    status: StockOutOrderStatus
    special_status: StockOutSpecialStatus = "无"
    outbound_type: StockOutType
    outbound_at: datetime
    customer_name: str | None = None
    account_id: uuid.UUID | None = None
    account_name: str | None = None
    handler_name: str | None = None
    warehouse_name: str
    remark: str | None = None
    total_vehicle_types: int
    total_quantity: int
    total_amount: Decimal
    manual_total_amount: Decimal | None = None
    received_amount: Decimal | None = None
    confirmed_at: datetime | None = None
    voided_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class StockOutOrderDetailOut(StockOutOrderSummaryOut):
    items: list[StockOutOrderItemOut]


class StockOutOrderListResponse(BaseModel):
    total: int
    items: list[StockOutOrderSummaryOut]


class StockOutMetaOut(BaseModel):
    accounts: list[StockOutAccountOption]
    customers: list[str]
    handlers: list[str]
    warehouses: list[str]
    outbound_types: list[StockOutType]
    product_options: list[StockOutProductOption]


class StockOutStatsOut(BaseModel):
    today_confirmed_count: int
    month_confirmed_quantity: int
    draft_count: int
    month_confirmed_amount: Decimal
