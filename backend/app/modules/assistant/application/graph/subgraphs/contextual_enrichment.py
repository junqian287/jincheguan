from __future__ import annotations

from app.modules.assistant.application.graph.subgraphs import resolve_business_subgraph
from app.modules.assistant.application.main_agent_service import MainAgentDecision, MainAgentService


PURCHASE_AND_SALES_DRAFT_CONTEXT_METHODS: tuple[str, ...] = (
    "_enrich_contextual_purchase_order_draft",
    "_enrich_contextual_stock_in_draft",
    "_enrich_contextual_purchase_return_draft",
    "_enrich_contextual_purchase_exchange_draft",
    "_enrich_contextual_sales_return_draft",
    "_enrich_contextual_sales_exchange_draft",
    "_enrich_contextual_stock_out_draft",
)


CONTEXTUAL_ENRICHMENT_METHODS_BY_SUBGRAPH: dict[str, tuple[str, ...]] = {
    "inventory": (
        "_enrich_contextual_inventory_query",
        "_enrich_contextual_inventory_unit_transfer",
        "_enrich_contextual_inventory_stocktake",
        "_enrich_contextual_vehicle_status_query",
        "_enrich_contextual_vehicle_write",
    ),
    "catalog": (
        "_enrich_contextual_product_write",
        "_enrich_contextual_color_group_write",
    ),
    "purchase": (
        *PURCHASE_AND_SALES_DRAFT_CONTEXT_METHODS,
        "_enrich_contextual_counterparty_business_query",
        "_enrich_contextual_document_status_query",
        "_enrich_contextual_purchase_order_mark_inbound",
        "_enrich_contextual_business_draft_write",
    ),
    "sales": (
        *PURCHASE_AND_SALES_DRAFT_CONTEXT_METHODS,
        "_enrich_contextual_counterparty_business_query",
        "_enrich_contextual_document_status_query",
        "_enrich_contextual_business_draft_write",
    ),
    "counterparty": (
        "_enrich_contextual_counterparty_query",
        "_enrich_contextual_counterparty_write",
    ),
    "finance": (
        "_enrich_contextual_counterparty_business_query",
        "_enrich_contextual_financial_record_write",
        "_enrich_contextual_account_transaction_query",
        "_enrich_contextual_account_write",
    ),
    "admin": (
        "_enrich_contextual_profile_update",
        "_enrich_contextual_warehouse_write",
        "_enrich_contextual_admin_user_write",
        "_enrich_contextual_platform_company_write",
        "_enrich_contextual_business_settings_update",
    ),
    "knowledge": (
        "_enrich_contextual_document_status_query",
        "_enrich_contextual_document_draft_delete",
        "_enrich_contextual_file_upload_policy",
        "_enrich_contextual_knowledge",
    ),
    "audit": (
        "_enrich_contextual_business_overview",
        "_enrich_contextual_audit_log_query",
    ),
}


async def enrich_business_subgraph_decision(
    *,
    main_agent_service: MainAgentService,
    subgraph_key: str | None,
    decision: MainAgentDecision,
    message: str,
    conversation_history: list,
    runtime_context,
) -> MainAgentDecision:
    effective_subgraph_key = subgraph_key
    if effective_subgraph_key is None:
        subgraph = resolve_business_subgraph(decision.intent)
        effective_subgraph_key = subgraph.key if subgraph is not None else None
    if effective_subgraph_key is None:
        return decision

    for method_name in CONTEXTUAL_ENRICHMENT_METHODS_BY_SUBGRAPH.get(effective_subgraph_key, ()):
        method = getattr(main_agent_service, method_name)
        decision = await method(
            decision=decision,
            message=message,
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
    return decision
