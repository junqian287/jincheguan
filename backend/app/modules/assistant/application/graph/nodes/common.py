from __future__ import annotations

from typing import Any

from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import MainAgentDecision
from app.modules.assistant.contracts.main_agent import AssistantAgentTraceStep, AssistantMainMessageOut


def has_response(state: AssistantGraphState) -> bool:
    return isinstance(state.get("response"), AssistantMainMessageOut)


def decision_from_state(state: AssistantGraphState) -> MainAgentDecision:
    decision = state.get("decision")
    if isinstance(decision, MainAgentDecision):
        return decision
    return MainAgentDecision(
        intent="unknown",
        summary="LangGraph 尚未得到意图判断。",
        model=None,
    )


def agent_trace(state: AssistantGraphState) -> list[AssistantAgentTraceStep]:
    return list(state.get("agent_trace") or [])


def decision_update(
    state: AssistantGraphState,
    decision: MainAgentDecision,
    trace: list[AssistantAgentTraceStep],
    *,
    node: str,
    status: str,
) -> dict[str, Any]:
    return {
        "decision": decision,
        "intent": decision.intent,
        "tool_name": decision.tool_name,
        "arguments": decision.arguments,
        "agent_trace": trace,
        "graph_trace": append_graph_trace(state, node, status),
    }


def append_graph_trace(
    state: AssistantGraphState,
    node: str,
    status: str,
) -> list[dict[str, Any]]:
    trace = list(state.get("graph_trace") or [])
    trace.append({"node": node, "status": status})
    return trace
