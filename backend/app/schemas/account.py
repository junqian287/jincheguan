import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AccountType = Literal["银行卡", "微信", "支付宝", "现金", "其他"]
AccountStatus = Literal["启用", "停用"]
AccountTransactionEntryType = Literal["收入", "支出"]


class AccountUpsert(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    account_type: AccountType
    institution_name: str | None = Field(None, max_length=100)
    account_holder: str | None = Field(None, max_length=50)
    initial_balance: Decimal = Field(default=Decimal("0"), ge=0)
    status: AccountStatus = "启用"
    remark: str | None = Field(None, max_length=500)


class AccountAdjustInput(BaseModel):
    entry_type: AccountTransactionEntryType
    amount: Decimal = Field(..., gt=0)
    occurred_at: datetime | None = None
    remark: str | None = Field(None, max_length=500)


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_no: str
    name: str
    account_type: AccountType
    institution_name: str | None = None
    account_holder: str | None = None
    balance: Decimal
    status: AccountStatus
    remark: str | None = None
    created_at: datetime
    updated_at: datetime


class AccountTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    transaction_no: str
    entry_type: AccountTransactionEntryType
    amount: Decimal
    balance_before: Decimal
    balance_after: Decimal
    occurred_at: datetime
    source_type: str
    source_id: uuid.UUID | None = None
    source_no: str | None = None
    counterparty_name: str | None = None
    remark: str | None = None
    created_at: datetime
    updated_at: datetime


class AccountListResponse(BaseModel):
    total: int
    items: list[AccountOut]


class AccountTransactionListResponse(BaseModel):
    total: int
    items: list[AccountTransactionOut]


class AccountStatsOut(BaseModel):
    total_balance: Decimal
    enabled_accounts: int
    month_income: Decimal
    month_expense: Decimal
