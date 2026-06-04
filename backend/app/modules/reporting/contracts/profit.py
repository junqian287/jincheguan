import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

ProfitEventType = Literal["sale", "return", "exchange_return", "exchange_sale"]
ProfitCostStatus = Literal["resolved", "missing"]


class ProfitSummaryOut(BaseModel):
    period_start: datetime | None = None
    period_end: datetime | None = None
    net_sales_amount: Decimal
    cost_amount: Decimal
    gross_profit: Decimal
    gross_margin: Decimal | None = None
    sold_quantity: int
    return_exchange_quantity: int
    net_quantity: int
    cost_missing_count: int


class ProfitLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: ProfitEventType
    event_at: datetime
    business_type: str | None = None
    source_order_type: str
    source_order_id: uuid.UUID
    source_order_no: str
    related_stock_out_order_id: uuid.UUID | None = None
    related_stock_out_order_no: str | None = None
    frame_number: str
    vehicle_id: uuid.UUID
    sku_id: uuid.UUID
    vehicle_name: str
    brand: str
    vehicle_category: str | None = None
    vehicle_type: str | None = None
    battery_spec: str | None = None
    sku_color: str | None = None
    customer_name: str | None = None
    handler_name: str | None = None
    quantity_change: int
    sale_amount: Decimal
    cost_amount: Decimal
    gross_profit: Decimal
    gross_margin: Decimal | None = None
    cost_status: ProfitCostStatus
    stock_in_order_id: uuid.UUID | None = None
    stock_in_order_no: str | None = None
    inbound_at: datetime | None = None


class ProfitLineListResponse(BaseModel):
    total: int
    items: list[ProfitLineOut]
