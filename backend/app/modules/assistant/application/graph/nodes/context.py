from __future__ import annotations

from typing import Any

from app.modules.assistant.application.context_layer import build_runtime_context
from app.modules.assistant.application.graph.nodes.common import append_graph_trace, has_response
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import MainAgentService, _extract_stock_in_context_override
from app.modules.identity.domain.user import User


async def load_context_update(
    *,
    main_agent_service: MainAgentService,
    current_user: User,
    state: AssistantGraphState,
) -> dict[str, Any]:
    message = state.get("user_message") or ""
    conversation_id = state["conversation_id"]
    context_override = _extract_stock_in_context_override(message)
    page_context = state.get("page_context")
    runtime_context = build_runtime_context(current_user=current_user, page_context=page_context)
    return {
        "runtime_context": runtime_context,
        "conversation_history": await main_agent_service.memory.list_recent_conversation_messages(conversation_id),
        "active_task_context": await main_agent_service.memory.load_task_context(conversation_id),
        "effective_supplier_name": state.get("supplier_name") or context_override.supplier_name,
        "effective_warehouse_name": state.get("warehouse_name") or context_override.warehouse_name,
        "has_active_stock_in_context": await main_agent_service.stock_in_agent.has_active_stock_in_context(
            conversation_id
        ),
        "graph_trace": append_graph_trace(state, "load_context", "loaded"),
    }


def resolve_context_update(state: AssistantGraphState) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "context_resolver", "skipped")}
    return {
        "graph_trace": append_graph_trace(state, "context_resolver", "ready"),
    }
