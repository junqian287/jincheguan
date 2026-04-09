import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.counterparty import CounterpartyRole

FinancialEntryType = Literal["收入", "支出"]
FinancialRecordStatus = Literal["已结清", "未结清"]
RelatedOrderType = Literal["无", "入库单", "出库单"]


class FinancialCounterpartyOption(BaseModel):
    id: uuid.UUID
    name: str
    roles: list[CounterpartyRole] = Field(default_factory=list)


class FinancialRelatedOrderOption(BaseModel):
    id: uuid.UUID
    related_order_type: RelatedOrderType
    order_no: str
    counterparty_name: str | None = None
    amount: Decimal
    occurred_at: datetime


class FinancialRecordUpsert(BaseModel):
    entry_type: FinancialEntryType
    category: str = Field(..., max_length=50)
    amount: Decimal = Field(..., gt=0)
    occurred_at: datetime | None = None
    counterparty_id: uuid.UUID | None = None
    counterparty_name: str | None = Field(None, max_length=100)
    handler_name: str | None = Field(None, max_length=50)
    payment_method: str | None = Field(None, max_length=30)
    status: FinancialRecordStatus = "已结清"
    related_order_type: RelatedOrderType = "无"
    related_order_id: uuid.UUID | None = None
    remark: str | None = Field(None, max_length=500)


class FinancialRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    record_no: str
    entry_type: FinancialEntryType
    category: str
    amount: Decimal
    occurred_at: datetime
    counterparty_id: uuid.UUID | None = None
    counterparty_name: str | None = None
    handler_name: str | None = None
    payment_method: str | None = None
    status: FinancialRecordStatus
    related_order_type: RelatedOrderType
    related_order_id: uuid.UUID | None = None
    related_order_no: str | None = None
    remark: str | None = None
    created_at: datetime
    updated_at: datetime


class FinancialRecordListResponse(BaseModel):
    total: int
    items: list[FinancialRecordOut]


class FinancialMetaOut(BaseModel):
    counterparties: list[FinancialCounterpartyOption]
    handlers: list[str]
    income_categories: list[str]
    expense_categories: list[str]
    payment_methods: list[str]
    statuses: list[FinancialRecordStatus]
    related_order_options: list[FinancialRelatedOrderOption]


class FinancialStatsOut(BaseModel):
    month_income: Decimal
    month_expense: Decimal
    month_net: Decimal
    unsettled_amount: Decimal
