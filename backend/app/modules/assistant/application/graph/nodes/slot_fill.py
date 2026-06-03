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
from app.modules.assistant.application.graph.subgraphs.business_intent_repair import repair_obvious_business_decision
from app.modules.assistant.application.graph.subgraphs.pending_fields import (
    repair_pending_field_decision,
    resume_pending_tool_decision,
)
from app.modules.assistant.application.main_agent_service import (
    MainAgentService,
    _should_clear_active_task_for_new_decision,
)
from app.modules.assistant.contracts.main_agent import AssistantAgentTraceStep


async def fill_slots_update(
    *,
    main_agent_service: MainAgentService,
    state: AssistantGraphState,
) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "slot_fill", "skipped")}

    updates = resume_pending_fields_update(state)
    next_state: AssistantGraphState = {**state, **updates}
    updates = repair_business_intent_update(next_state)
    next_state = {**next_state, **updates}
    return await clear_active_task_update(main_agent_service=main_agent_service, state=next_state)


def resume_pending_fields_update(state: AssistantGraphState) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "resume_pending_fields", "skipped")}

    decision = decision_from_state(state)
    trace = agent_trace(state)
    active_task_context = state.get("active_task_context")
    message = state.get("user_message") or ""
    decision = resume_pending_tool_decision(
        active_task_context=active_task_context,
        decision=decision,
    )
    pending_field_decision = repair_pending_field_decision(
        active_task_context=active_task_context,
        decision=decision,
        message=message,
    )
    if pending_field_decision != decision:
        decision = pending_field_decision
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="repair_pending_fields",
                status="completed",
                summary=decision.summary,
                tool=decision.tool_name,
                model=decision.model,
            )
        )

    status = "repaired" if any(step.action == "repair_pending_fields" for step in trace) else "clear"
    return decision_update(state, decision, trace, node="resume_pending_fields", status=status)


def repair_business_intent_update(state: AssistantGraphState) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "business_intent_repair", "skipped")}

    decision = decision_from_state(state)
    trace = agent_trace(state)
    message = state.get("user_message") or ""
    repaired_decision = repair_obvious_business_decision(decision=decision, message=message)
    if repaired_decision != decision:
        decision = repaired_decision
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="repair_business_intent",
                status="completed",
                summary=decision.summary,
                tool=decision.tool_name,
                model=decision.model,
            )
        )

    status = "repaired" if any(step.action == "repair_business_intent" for step in trace) else "clear"
    return decision_update(state, decision, trace, node="business_intent_repair", status=status)


async def clear_active_task_update(
    *,
    main_agent_service: MainAgentService,
    state: AssistantGraphState,
) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "active_task_cleanup", "skipped")}

    decision = decision_from_state(state)
    trace = agent_trace(state)
    active_task_context = state.get("active_task_context")
    updates: dict[str, Any] = decision_update(state, decision, trace, node="active_task_cleanup", status="clear")
    if _should_clear_active_task_for_new_decision(
        active_task_context=active_task_context,
        decision=decision,
    ):
        await main_agent_service.memory.clear_task_context(state["conversation_id"])
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="clear_active_task_context",
                status="completed",
                summary="用户转向新的业务意图，已清理上一次未完成操作。",
                tool=None,
                model=None,
            )
        )
        updates["active_task_context"] = None
        updates["agent_trace"] = trace
        updates["graph_trace"] = append_graph_trace(state, "active_task_cleanup", "cleared")
    return updates
