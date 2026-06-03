from __future__ import annotations

from typing import Any

from app.modules.assistant.application.graph.nodes.common import append_graph_trace
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import (
    _format_forced_capability_help_reply,
    _format_forced_risk_boundary_reply,
    _format_forced_unsupported_boundary_reply,
)


def evaluate_business_boundary(state: AssistantGraphState) -> dict[str, Any]:
    message = state.get("user_message") or ""
    risk_reply = _format_forced_risk_boundary_reply(message)
    unsupported_reply = None if risk_reply else _format_forced_unsupported_boundary_reply(message)
    return {
        "forced_risk_boundary_reply": risk_reply,
        "forced_boundary_reply": unsupported_reply,
        "boundary_result": "matched" if risk_reply or unsupported_reply else "clear",
        "graph_trace": append_graph_trace(state, "business_boundary", "completed"),
    }


def evaluate_capability_boundary(state: AssistantGraphState) -> dict[str, Any]:
    message = state.get("user_message") or ""
    return {
        "capability_help_reply": _format_forced_capability_help_reply(message),
        "capability_result": "evaluated",
        "graph_trace": append_graph_trace(state, "capability_boundary", "completed"),
    }
