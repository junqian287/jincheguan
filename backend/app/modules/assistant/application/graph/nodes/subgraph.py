from __future__ import annotations

from typing import Any

from app.modules.assistant.application.graph.nodes.common import (
    append_graph_trace,
    decision_update,
    decision_from_state,
    has_response,
)
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.graph.subgraphs import resolve_business_subgraph
from app.modules.assistant.application.graph.subgraphs.contextual_enrichment import enrich_business_subgraph_decision
from app.modules.assistant.application.main_agent_service import MainAgentService


def business_subgraph_router_update(state: AssistantGraphState) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "business_subgraph_router", "skipped")}

    decision = decision_from_state(state)
    subgraph = resolve_business_subgraph(decision.intent)
    if subgraph is None:
        return {
            "business_subgraph_key": None,
            "business_subgraph_name": None,
            "graph_trace": append_graph_trace(state, "business_subgraph_router", "skipped"),
        }

    return {
        "business_subgraph_key": subgraph.key,
        "business_subgraph_name": subgraph.name,
        "graph_trace": append_graph_trace(state, "business_subgraph_router", subgraph.key),
    }


async def contextual_enrichment_update(
    *,
    main_agent_service: MainAgentService,
    state: AssistantGraphState,
) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "contextual_enrichment", "skipped")}

    decision = decision_from_state(state)
    enriched_decision = await enrich_business_subgraph_decision(
        main_agent_service=main_agent_service,
        subgraph_key=state.get("business_subgraph_key"),
        decision=decision,
        message=state.get("user_message") or "",
        conversation_history=state.get("conversation_history", []),
        runtime_context=state["runtime_context"],
    )
    subgraph = resolve_business_subgraph(enriched_decision.intent)
    status = subgraph.key if subgraph is not None else "skipped"
    updates = decision_update(
        state,
        enriched_decision,
        list(state.get("agent_trace") or []),
        node="contextual_enrichment",
        status=status,
    )
    updates["business_subgraph_key"] = subgraph.key if subgraph is not None else None
    updates["business_subgraph_name"] = subgraph.name if subgraph is not None else None
    return updates
