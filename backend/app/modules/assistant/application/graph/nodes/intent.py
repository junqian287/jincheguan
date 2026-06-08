from __future__ import annotations

from typing import Any

from app.modules.assistant.application.graph.nodes.common import (
    agent_trace,
    append_graph_trace,
    decision_update,
    has_response,
)
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import (
    MainAgentService,
    _build_active_stock_in_resume_decision,
    _build_pending_confirmation_decision,
    _format_active_task_cancel_message,
    _format_main_agent_unavailable_message,
    _is_active_task_cancel,
)
from app.modules.assistant.application.router.local_router import (
    build_image_stock_in_decision as _build_image_stock_in_decision,
    format_local_fast_path_reply as _format_local_fast_path_reply,
)
from app.modules.assistant.application.router.route_types import MainAgentDecision
from app.modules.assistant.contracts.main_agent import AssistantAgentTraceStep, AssistantMainMessageOut


async def intent_router_update(
    *,
    main_agent_service: MainAgentService,
    state: AssistantGraphState,
) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "intent_router", "skipped")}

    message = state.get("user_message") or ""
    active_task_context = state.get("active_task_context")
    trace = agent_trace(state)
    boundary_response = build_forced_boundary_response(state=state, trace=trace)
    if boundary_response is not None:
        decision = MainAgentDecision(
            intent=boundary_response.intent,
            summary="请求命中明确边界，未调用意图模型。",
            model=None,
        )
        return {
            **decision_update(state, decision, trace, node="intent_router", status="completed"),
            "response": boundary_response,
            "final_message": boundary_response.message,
        }

    pending_confirmation_decision = _build_pending_confirmation_decision(
        active_task_context=active_task_context,
        message=message,
    )
    if pending_confirmation_decision is not None:
        decision = pending_confirmation_decision
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="resume_confirmation",
                status="completed",
                summary=decision.summary,
                tool=decision.tool_name,
                model=decision.model,
            )
        )
        return decision_update(state, decision, trace, node="intent_router", status="completed")

    if _is_active_task_cancel(active_task_context=active_task_context, message=message):
        await main_agent_service.memory.clear_task_context(state["conversation_id"])
        decision = MainAgentDecision(
            intent="general_chat",
            summary="用户取消了上一次未完成操作。",
            model=None,
        )
        response = AssistantMainMessageOut(
            intent="general_chat",
            message=_format_active_task_cancel_message(active_task_context),
            agent_trace=trace,
            conversation_id=state["conversation_id"],
        )
        return {
            **decision_update(state, decision, trace, node="intent_router", status="completed"),
            "response": response,
            "final_message": response.message,
            "active_task_context": None,
        }

    local_reply = _format_local_fast_path_reply(message)
    if local_reply is not None and not state.get("images"):
        decision = MainAgentDecision(
            intent="general_chat",
            summary="命中本地快速路径，未调用大模型。",
            model=None,
        )
        trace.append(
            AssistantAgentTraceStep(
                agent="local_fast_path",
                action="reply_general",
                status="completed",
                summary=decision.summary,
            )
        )
        response = AssistantMainMessageOut(
            intent="general_chat",
            message=local_reply,
            agent_trace=trace,
            conversation_id=state["conversation_id"],
        )
        return {
            **decision_update(state, decision, trace, node="intent_router", status="completed"),
            "response": response,
            "final_message": response.message,
        }

    stock_in_resume_decision = _build_active_stock_in_resume_decision(
        active_task_context=active_task_context,
        message=message,
        has_images=bool(state.get("images")),
    )
    if stock_in_resume_decision is not None:
        decision = stock_in_resume_decision
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="resume_stock_in_context",
                status="completed",
                summary=decision.summary,
                tool=decision.tool_name,
                model=decision.model,
            )
        )
        return decision_update(state, decision, trace, node="intent_router", status="completed")

    image_stock_in_decision = _build_image_stock_in_decision(
        message=message,
        has_images=bool(state.get("images")),
    )
    if image_stock_in_decision is not None:
        decision = image_stock_in_decision
        trace.append(
            AssistantAgentTraceStep(
                agent="local_router",
                action="image_stock_in_fast_path",
                status="completed",
                summary=decision.summary,
                tool=decision.tool_name,
                model=decision.model,
            )
        )
        return decision_update(state, decision, trace, node="intent_router", status="completed")

    decision = await main_agent_service._decide_intent(
        message=message,
        has_images=bool(state.get("images")) or bool(state.get("has_active_stock_in_context")),
        trace=trace,
        runtime_context=state["runtime_context"],
        conversation_history=state.get("conversation_history", []),
        active_task_context=active_task_context,
    )
    if decision.model_unavailable:
        response = build_model_unavailable_response(state=state, decision=decision, trace=trace)
        return {
            **decision_update(state, decision, trace, node="intent_router", status="failed"),
            "response": response,
            "final_message": response.message,
        }
    return decision_update(state, decision, trace, node="intent_router", status="completed")


def build_forced_boundary_response(
    *,
    state: AssistantGraphState,
    trace: list[AssistantAgentTraceStep],
) -> AssistantMainMessageOut | None:
    risk_boundary_reply = state.get("forced_risk_boundary_reply")
    unavailable_boundary_reply = state.get("forced_boundary_reply")
    if not risk_boundary_reply and not unavailable_boundary_reply:
        return None
    trace.append(
        AssistantAgentTraceStep(
            agent="main_agent",
            action="boundary_guard",
            status="skipped",
            summary="请求命中明确边界，未调用意图模型或工具。",
        )
    )
    return AssistantMainMessageOut(
        intent="risk_boundary" if risk_boundary_reply else "unknown",
        message=risk_boundary_reply or unavailable_boundary_reply or "",
        agent_trace=trace,
        conversation_id=state["conversation_id"],
    )


def build_model_unavailable_response(
    *,
    state: AssistantGraphState,
    decision: MainAgentDecision,
    trace: list[AssistantAgentTraceStep],
) -> AssistantMainMessageOut:
    risk_boundary_reply = state.get("forced_risk_boundary_reply")
    unavailable_boundary_reply = state.get("forced_boundary_reply")
    if risk_boundary_reply or unavailable_boundary_reply:
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="boundary_guard",
                status="skipped",
                summary="主模型不可用，但请求命中明确边界。",
            )
        )
    capability_help_reply = None if risk_boundary_reply or unavailable_boundary_reply else state.get(
        "capability_help_reply"
    )
    if capability_help_reply:
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="capability_help",
                status="completed",
                summary="主模型不可用，但用户明确询问 AI 助手能力。",
            )
        )
    return AssistantMainMessageOut(
        intent=(
            "risk_boundary"
            if risk_boundary_reply
            else ("capability_help" if capability_help_reply else decision.intent)
        ),
        message=risk_boundary_reply
        or unavailable_boundary_reply
        or capability_help_reply
        or _format_main_agent_unavailable_message(decision.error_summary),
        agent_trace=trace,
        conversation_id=state["conversation_id"],
    )
