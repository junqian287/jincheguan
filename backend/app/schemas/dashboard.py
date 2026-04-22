import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

DashboardTone = Literal["slate", "blue", "amber", "red", "green"]


class DashboardHeroOut(BaseModel):
    current_period_start: datetime
    current_period_end: datetime
    month_income: Decimal
    month_expense: Decimal
    month_net: Decimal
    previous_month_net: Decimal
    net_change_amount: Decimal
    net_change_rate: float | None = None


class DashboardKpisOut(BaseModel):
    total_stock: int
    inventory_value: Decimal
    pending_documents: int
    unsettled_amount: Decimal
    low_stock_models: int
    out_of_stock_models: int
    unsettled_record_count: int
    missing_vehicle_profile_count: int


class DashboardTodoItemOut(BaseModel):
    key: str
    label: str
    count: int
    href: str
    tone: DashboardTone = "slate"


class DashboardRiskItemOut(BaseModel):
    vehicle_id: uuid.UUID
    vehicle_name: str
    brand: str
    current_stock: int
    stock_warning: int
    status_label: str
    progress: int
    href: str
    tone: DashboardTone = "amber"


class DashboardRecentDocumentOut(BaseModel):
    id: uuid.UUID
    document_no: str
    document_type: str
    counterparty_name: str | None = None
    amount: Decimal
    status: str
    happened_at: datetime
    href: str


class DashboardTrendPointOut(BaseModel):
    label: str
    period_start: datetime
    period_end: datetime
    income: Decimal
    expense: Decimal
    net: Decimal


class DashboardOverviewOut(BaseModel):
    generated_at: datetime
    hero: DashboardHeroOut
    kpis: DashboardKpisOut
    todo_items: list[DashboardTodoItemOut]
    risk_items: list[DashboardRiskItemOut]
    recent_documents: list[DashboardRecentDocumentOut]
    monthly_trend: list[DashboardTrendPointOut]
    weekly_trend: list[DashboardTrendPointOut]
