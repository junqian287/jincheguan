import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

PurchaseDocumentKind = Literal[
    "purchase_order",
    "stock_in",
    "purchase_return",
    "purchase_exchange",
]


class PurchaseDocumentRowOut(BaseModel):
    id: uuid.UUID
    document_kind: PurchaseDocumentKind
    document_type_label: str
    order_no: str
    counterparty_name: str | None = None
    total_items: int
    total_quantity: int
    amount: Decimal | None = None
    status: str
    business_at: datetime
    business_type: str | None = None
    source_order_no: str | None = None


class PurchaseDocumentListResponse(BaseModel):
    total: int
    items: list[PurchaseDocumentRowOut]
