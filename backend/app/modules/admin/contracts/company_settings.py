from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class CompanySettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_stock_warning: int = Field(..., ge=0, le=999)
    finance_income_categories: list[str] = Field(default_factory=list)
    finance_expense_categories: list[str] = Field(default_factory=list)
    finance_payment_methods: list[str] = Field(default_factory=list)


class CompanySettingsOut(CompanySettingsUpdate):
    model_config = ConfigDict(from_attributes=True)

    created_at: datetime
    updated_at: datetime
