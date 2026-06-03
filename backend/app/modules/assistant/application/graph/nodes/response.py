from __future__ import annotations

from typing import Any

from app.modules.assistant.application.graph.nodes.common import append_graph_trace
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import MainAgentDecision, MainAgentService
from app.modules.assistant.contracts.main_agent import AssistantMainMessageOut


def result_formatter_update(state: AssistantGraphState) -> dict[str, Any]:
    response = state.get("response")
    if not isinstance(response, AssistantMainMessageOut):
        return {"graph_trace": append_graph_trace(state, "result_formatter", "failed")}
    return {
        "intent": response.intent,
        "final_message": response.message,
        "agent_trace": response.agent_trace,
        "graph_trace": append_graph_trace(state, "result_formatter", "completed"),
    }


async def final_response_update(
    *,
    main_agent_service: MainAgentService,
    state: AssistantGraphState,
) -> dict[str, Any]:
    response = state.get("response")
    if not isinstance(response, AssistantMainMessageOut):
        return {"graph_trace": append_graph_trace(state, "final_response", "failed")}
    decision = state.get("decision")
    if not isinstance(decision, MainAgentDecision):
        decision = MainAgentDecision(
            intent=response.intent,
            summary="LangGraph 已生成回复。",
            model=None,
        )
    graph_trace = append_graph_trace(state, "final_response", "completed")
    audit_graph_trace = append_graph_trace({"graph_trace": graph_trace}, "record_trace", "completed")
    await main_agent_service._remember_conversation_turns(
        conversation_id=state["conversation_id"],
        user_message=state.get("user_message") or "",
        images=state.get("images", []),
        decision=decision,
        response=response,
        runtime_context=state["runtime_context"],
    )
    await main_agent_service._log_assistant_run(
        message=state.get("user_message") or "",
        has_images=bool(state.get("images")),
        decision=decision,
        response=response,
        runtime_context=state["runtime_context"],
        graph_trace=audit_graph_trace,
        tool_result=state.get("tool_result"),
    )
    return {
        "decision": decision,
        "graph_trace": graph_trace,
    }


def record_trace_update(state: AssistantGraphState) -> dict[str, Any]:
    return {
        "graph_trace": append_graph_trace(state, "record_trace", "completed"),
    }
