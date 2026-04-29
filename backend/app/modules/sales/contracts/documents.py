import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

SalesDocumentKind = Literal["stock_out", "sales_return", "sales_exchange"]
SalesDocumentBusinessType = Literal["零售", "批发"]


class SalesDocumentRowOut(BaseModel):
    id: uuid.UUID
    document_kind: SalesDocumentKind
    document_type_label: str
    order_no: str
    counterparty_name: str | None = None
    total_items: int
    total_quantity: int
    amount: Decimal
    status: str
    business_at: datetime
    business_type: SalesDocumentBusinessType
    source_order_no: str | None = None


class SalesDocumentListResponse(BaseModel):
    total: int
    items: list[SalesDocumentRowOut]
