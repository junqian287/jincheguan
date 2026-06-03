from __future__ import annotations

from typing import Any

from app.modules.assistant.application.graph.nodes.common import (
    agent_trace,
    append_graph_trace,
    decision_from_state,
    decision_update,
    has_response,
)
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import (
    MainAgentDecision,
    MainAgentService,
    _tool_name_for_intent,
)
from app.modules.assistant.contracts.main_agent import AssistantAgentTraceStep, AssistantMainMessageOut


async def check_missing_fields_update(
    *,
    main_agent_service: MainAgentService,
    state: AssistantGraphState,
) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "missing_fields", "skipped")}
    if state.get("forced_risk_boundary_reply") or state.get("forced_boundary_reply"):
        return {"graph_trace": append_graph_trace(state, "missing_fields", "skipped")}

    decision = decision_from_state(state)
    tool_name = decision.tool_name or _tool_name_for_intent(decision.intent)
    if tool_name in {"purchase_order_mark_inbound"}:
        return {"graph_trace": append_graph_trace(state, "missing_fields", "delegated")}
    inspection = main_agent_service.tool_gateway.inspect_missing_fields(
        tool_name=tool_name,
        arguments=decision.arguments,
    )
    effective_decision = _decision_with_validated_arguments(decision, inspection.arguments)
    trace = agent_trace(state)

    if not inspection.missing_fields or not inspection.message:
        return {
            **decision_update(
                state,
                effective_decision,
                trace,
                node="missing_fields",
                status="clear",
            ),
            "missing_fields": [],
            "missing_fields_status": "clear",
        }

    await main_agent_service.memory.save_task_context(
        conversation_id=state["conversation_id"],
        task_type=effective_decision.intent,
        status="waiting_for_fields",
        payload={
            "tool_name": inspection.tool_name or tool_name,
            "arguments": effective_decision.arguments,
            "message": inspection.message,
            "missing_fields": inspection.missing_fields,
        },
    )
    return {
        **decision_update(
            state,
            effective_decision,
            trace,
            node="missing_fields",
            status="waiting_for_fields",
        ),
        "missing_fields": inspection.missing_fields,
        "missing_fields_status": "waiting_for_fields",
        "missing_fields_message": inspection.message,
    }


def prompt_missing_fields_update(state: AssistantGraphState) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "missing_field_prompt", "skipped")}
    if state.get("missing_fields_status") != "waiting_for_fields":
        return {"graph_trace": append_graph_trace(state, "missing_field_prompt", "skipped")}

    decision = decision_from_state(state)
    missing_fields = state.get("missing_fields") or []
    message = state.get("missing_fields_message") or "还缺少必要信息。请补充后我再继续处理。"
    trace = agent_trace(state)
    trace.append(
        AssistantAgentTraceStep(
            agent="main_agent",
            action="ask_missing_fields",
            status="completed",
            summary=f"缺少或无法确认：{'、'.join(missing_fields)}" if missing_fields else "缺少必要信息。",
            tool=decision.tool_name,
            model=decision.model,
        )
    )
    response = AssistantMainMessageOut(
        intent=decision.intent,
        message=message,
        agent_trace=trace,
        conversation_id=state["conversation_id"],
    )
    return {
        "response": response,
        "agent_trace": trace,
        "final_message": response.message,
        "graph_trace": append_graph_trace(state, "missing_field_prompt", "completed"),
    }


def _decision_with_validated_arguments(
    decision: MainAgentDecision,
    arguments: dict[str, Any],
) -> MainAgentDecision:
    if arguments == decision.arguments:
        return decision
    return MainAgentDecision(
        intent=decision.intent,
        summary=decision.summary,
        model=decision.model,
        tool_name=decision.tool_name,
        arguments=arguments,
        model_unavailable=decision.model_unavailable,
    )
