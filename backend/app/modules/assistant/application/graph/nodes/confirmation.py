from __future__ import annotations

from typing import Any

from app.modules.assistant.application.graph.nodes.common import (
    append_graph_trace,
    decision_from_state,
    has_response,
)
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import _tool_name_for_intent
from app.modules.assistant.application.tool_gateway import AssistantToolGateway, _requires_write_confirmation


def confirmation_gate_update(
    state: AssistantGraphState,
    *,
    tool_gateway: AssistantToolGateway | None = None,
) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "confirmation_gate", "skipped")}
    decision = decision_from_state(state)
    tool_name = decision.tool_name or _tool_name_for_intent(decision.intent)
    spec = tool_gateway.tools.get(tool_name) if tool_gateway is not None and tool_name else None
    policy = spec.policy if spec is not None else None
    is_write_tool = bool(policy is not None and policy.write)
    requires_confirmation = bool(spec is not None and _requires_write_confirmation(spec))
    confirmation_status = "not_required"
    if requires_confirmation:
        confirmation_status = "required_delegated_to_tool_gateway"
    elif is_write_tool and spec is not None and getattr(spec, "confirmation_mode", "gateway") == "internal":
        confirmation_status = "required_delegated_to_tool_internal_state"
    return {
        "requires_confirmation": requires_confirmation,
        "confirmation_status": confirmation_status,
        "tool_policy_write": is_write_tool,
        "tool_policy_risk_level": policy.risk_level if policy is not None else None,
        "graph_trace": append_graph_trace(state, "confirmation_gate", "ready"),
    }
