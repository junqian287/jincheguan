from __future__ import annotations

from typing import Literal


AssistantWriteWorkflowState = Literal[
    "intent",
    "collect_fields",
    "validate",
    "waiting_for_fields",
    "draft_created",
    "pending_confirmation",
    "user_confirmed",
    "service_commit",
    "audit_recorded",
    "completed",
    "canceled",
    "failed",
]


WRITE_WORKFLOW_ORDER: tuple[AssistantWriteWorkflowState, ...] = (
    "intent",
    "collect_fields",
    "validate",
    "waiting_for_fields",
    "draft_created",
    "pending_confirmation",
    "user_confirmed",
    "service_commit",
    "audit_recorded",
    "completed",
)


HIGH_RISK_WRITE_INTENTS: frozenset[str] = frozenset(
    {
        "stock_in",
        "stock_in_draft",
        "stock_in_confirm",
        "stock_out_draft",
        "stock_out_confirm",
        "purchase_order_draft",
        "purchase_return_draft",
        "purchase_exchange_draft",
        "sales_return_draft",
        "sales_exchange_draft",
        "financial_record_create",
        "financial_record_pay",
        "product_delete",
        "counterparty_delete",
        "admin_user_permission_update",
        "inventory_unit_transfer",
        "inventory_stocktake",
    }
)


def write_intent_requires_confirmation(intent: str) -> bool:
    return intent in HIGH_RISK_WRITE_INTENTS
