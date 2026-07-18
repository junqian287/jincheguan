import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.partners.contracts.counterparty import CounterpartyRole

FinancialEntryType = Literal["收入", "支出"]
FinancialRecordStatus = Literal["已结清", "未结清"]
FinancialReversalStatus = Literal["正常", "已冲销", "冲销记录"]
RelatedOrderType = Literal[
    "无",
    "入库单",
    "出库单",
    "采购下单",
    "采购退货",
    "采购换货",
    "销售退货",
    "销售换货",
]
FinancialAgingEntryType = Literal["全部", "收入", "支出"]


class FinancialAttachment(BaseModel):
    object_key: str
    access_url: str | None = None
    file_name: str = Field(..., max_length=255)
    content_type: str | None = Field(None, max_length=200)
    file_size: int | None = Field(None, ge=0)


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


class FinancialAccountOption(BaseModel):
    id: uuid.UUID
    name: str
    account_type: str
    balance: Decimal


class FinancialRecordUpsert(BaseModel):
    entry_type: FinancialEntryType
    category: str = Field(..., max_length=50)
    amount: Decimal = Field(..., gt=0)
    occurred_at: datetime | None = None
    account_id: uuid.UUID | None = None
    account_name: str | None = Field(None, max_length=50)
    counterparty_id: uuid.UUID | None = None
    counterparty_name: str | None = Field(None, max_length=100)
    handler_name: str | None = Field(None, max_length=50)
    payment_method: str | None = Field(None, max_length=30)
    status: FinancialRecordStatus = "已结清"
    related_order_type: RelatedOrderType = "无"
    related_order_id: uuid.UUID | None = None
    remark: str | None = Field(None, max_length=500)
    attachments: list[FinancialAttachment] = Field(default_factory=list)


class FinancialRecordPaymentInput(BaseModel):
    amount: Decimal = Field(..., ge=0)
    payment_method: str = Field(..., max_length=30)
    account_id: uuid.UUID | None = None
    attachments: list[FinancialAttachment] | None = None


class FinancialRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    record_no: str
    entry_type: FinancialEntryType
    category: str
    amount: Decimal
    reference_amount: Decimal | None = None
    occurred_at: datetime
    account_id: uuid.UUID | None = None
    account_name: str | None = None
    counterparty_id: uuid.UUID | None = None
    counterparty_name: str | None = None
    handler_name: str | None = None
    payment_method: str | None = None
    status: FinancialRecordStatus
    related_order_type: RelatedOrderType
    related_order_id: uuid.UUID | None = None
    related_order_no: str | None = None
    reversal_status: FinancialReversalStatus = "正常"
    reversal_of_record_id: uuid.UUID | None = None
    reversed_by_record_id: uuid.UUID | None = None
    reversed_at: datetime | None = None
    unsettled_amount: Decimal = Decimal("0")
    remark: str | None = None
    attachments: list[FinancialAttachment] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class FinancialRecordListResponse(BaseModel):
    total: int
    items: list[FinancialRecordOut]


class FinancialMetaOut(BaseModel):
    accounts: list["FinancialAccountOption"]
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


class FinancialStatementItem(BaseModel):
    id: uuid.UUID
    record_no: str
    occurred_at: datetime
    entry_type: FinancialEntryType
    category: str
    amount: Decimal
    unsettled_amount: Decimal
    status: FinancialRecordStatus
    account_name: str | None = None
    payment_method: str | None = None
    related_order_type: RelatedOrderType
    related_order_no: str | None = None
    reversal_status: FinancialReversalStatus = "正常"
    reversal_of_record_id: uuid.UUID | None = None
    reversed_by_record_id: uuid.UUID | None = None
    reversed_at: datetime | None = None
    remark: str | None = None
    attachment_count: int = 0


class FinancialStatementSummary(BaseModel):
    opening_balance: Decimal
    period_income: Decimal
    period_expense: Decimal
    period_net: Decimal
    unsettled_income: Decimal
    unsettled_expense: Decimal
    unsettled_balance: Decimal
    closing_balance: Decimal
    record_count: int


class FinancialStatementOut(BaseModel):
    company_name: str
    counterparty_name: str
    start_date: datetime | None = None
    end_date: datetime | None = None
    generated_at: datetime
    summary: FinancialStatementSummary
    items: list[FinancialStatementItem]


class FinancialAgingBucketSummary(BaseModel):
    key: str
    label: str
    total_amount: Decimal


class FinancialAgingCounterpartyItem(BaseModel):
    counterparty_name: str
    entry_type: FinancialEntryType
    current_amount: Decimal
    days_31_60_amount: Decimal
    days_61_90_amount: Decimal
    days_91_plus_amount: Decimal
    total_amount: Decimal
    record_count: int
    oldest_days: int
    latest_occurred_at: datetime | None = None


class FinancialAgingSummary(BaseModel):
    total_amount: Decimal
    total_counterparties: int
    total_records: int
    max_aging_days: int


class FinancialAgingOut(BaseModel):
    company_name: str
    entry_type: FinancialAgingEntryType
    counterparty_name: str | None = None
    as_of_date: datetime
    generated_at: datetime
    summary: FinancialAgingSummary
    buckets: list[FinancialAgingBucketSummary]
    items: list[FinancialAgingCounterpartyItem]
