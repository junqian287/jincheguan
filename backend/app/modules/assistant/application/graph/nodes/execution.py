from __future__ import annotations

from typing import Any

from app.modules.assistant.application.capability_registry import format_capability_help
from app.modules.assistant.application.graph.nodes.common import (
    agent_trace,
    append_graph_trace,
    decision_from_state,
    has_response,
)
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import (
    MainAgentDecision,
    MainAgentService,
    _format_unknown_boundary_reply,
    _tool_name_for_intent,
)
from app.modules.assistant.application.tool_gateway import AssistantToolExecutionRequest, AssistantToolResult
from app.modules.assistant.contracts.main_agent import (
    AssistantAgentTraceStep,
    AssistantConfirmationOut,
    AssistantMainMessageOut,
)


def _tool_trace_status(status: str) -> str:
    if status == "completed":
        return "completed"
    if status in {"needs_confirmation", "denied"}:
        return "skipped"
    return "failed"


def _tool_result_state(*, tool_name: str, tool_result: AssistantToolResult) -> dict[str, Any]:
    result: dict[str, Any] = {
        "tool_name": tool_name,
        "status": tool_result.status,
        "message": tool_result.message,
        "data": dict(tool_result.data),
    }
    if tool_result.stock_in is not None:
        result["stock_in"] = {
            "row_count": len(tool_result.stock_in.rows),
            "matched_count": tool_result.stock_in.matched_count,
            "issue_count": tool_result.stock_in.issue_count,
            "can_create_draft": tool_result.stock_in.can_create_draft,
            "can_confirm": tool_result.stock_in.can_confirm,
        }
    if tool_result.stock_in_auto is not None:
        result["stock_in_auto"] = tool_result.stock_in_auto.model_dump(mode="json")
    if tool_result.draft_order is not None:
        result["draft_order"] = tool_result.draft_order.model_dump(mode="json")
    return result


def _confirmation_from_tool_result(*, tool_name: str, tool_result: AssistantToolResult) -> AssistantConfirmationOut | None:
    if tool_result.status == "needs_confirmation":
        return AssistantConfirmationOut(
            type=tool_name,
            title="确认执行 AI 操作",
            summary=tool_result.message,
            risk_level=str(tool_result.data.get("risk_level") or "") or None,
            confirm_action=tool_name,
            confirmable=True,
        )
    if tool_result.stock_in_auto is not None and tool_result.stock_in_auto.status == "draft_created":
        order_id = str(tool_result.stock_in_auto.order_id) if tool_result.stock_in_auto.order_id else None
        return AssistantConfirmationOut(
            type="stock_in_draft",
            title="确认入库草稿",
            summary=tool_result.stock_in_auto.message,
            risk_level="L4",
            confirm_action="stock_in_confirm",
            edit_url=f"/stock-in?order_id={order_id}" if order_id else "/stock-in",
            confirmable=bool(order_id),
        )
    if tool_result.draft_order is not None and tool_result.draft_order.confirmable:
        confirm_action = "stock_out_confirm" if tool_result.draft_order.draft_type == "stock_out" else None
        return AssistantConfirmationOut(
            type=f"{tool_result.draft_order.draft_type}_draft",
            title="确认业务草稿",
            summary=tool_result.message,
            risk_level="L4",
            confirm_action=confirm_action,
            edit_url=tool_result.draft_order.edit_path,
            confirmable=confirm_action is not None,
        )
    return None


def _stock_in_editable_message(*, tool_result: AssistantToolResult, editable_draft: Any | None) -> str:
    if tool_result.stock_in_auto is None or editable_draft is None:
        return tool_result.message
    if tool_result.stock_in_auto.status not in {
        "waiting_for_vehicle_info",
        "waiting_for_supplier",
        "waiting_for_unit_cost",
        "waiting_for_confirmation",
    }:
        return tool_result.message

    stock_in = getattr(editable_draft, "stock_in", None)
    rows = getattr(stock_in, "rows", []) if stock_in is not None else []
    total = len(rows)
    errors = getattr(editable_draft, "validation_errors", []) or []
    if errors:
        return f"有 {total} 辆车需要确认信息。"
    return "请确认入库信息。"


async def execute_tool_update(
    *,
    main_agent_service: MainAgentService,
    state: AssistantGraphState,
) -> dict[str, Any]:
    if has_response(state):
        return {"graph_trace": append_graph_trace(state, "tool_execute", "skipped")}

    decision = decision_from_state(state)
    trace = agent_trace(state)
    response, final_decision, tool_result_state = await execute_decision(
        main_agent_service=main_agent_service,
        state=state,
        decision=decision,
        trace=trace,
    )
    return {
        "response": response,
        "intent": response.intent,
        "decision": final_decision,
        "agent_trace": response.agent_trace,
        "final_message": response.message,
        "tool_result": tool_result_state,
        "graph_trace": append_graph_trace(state, "tool_execute", "completed"),
    }


async def execute_decision(
    *,
    main_agent_service: MainAgentService,
    state: AssistantGraphState,
    decision: MainAgentDecision,
    trace: list[AssistantAgentTraceStep],
) -> tuple[AssistantMainMessageOut, MainAgentDecision, dict[str, Any] | None]:
    message = state.get("user_message") or ""
    forced_risk_boundary_reply = state.get("forced_risk_boundary_reply")
    forced_boundary_reply = state.get("forced_boundary_reply")
    if forced_risk_boundary_reply:
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="boundary_guard",
                status="skipped",
                summary="请求命中高风险动作边界，未调用工具。",
            )
        )
        return (
            AssistantMainMessageOut(
                intent="risk_boundary",
                message=forced_risk_boundary_reply,
                agent_trace=trace,
                conversation_id=state["conversation_id"],
            ),
            decision,
            None,
        )
    if forced_boundary_reply:
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="boundary_guard",
                status="skipped",
                summary="请求命中未接入能力边界，未调用工具。",
            )
        )
        return (
            AssistantMainMessageOut(
                intent="unknown",
                message=forced_boundary_reply,
                agent_trace=trace,
                conversation_id=state["conversation_id"],
            ),
            decision,
            None,
        )

    tool_request = AssistantToolExecutionRequest(
        message=message,
        images=state.get("images", []),
        supplier_name=state.get("effective_supplier_name"),
        warehouse_name=state.get("effective_warehouse_name"),
        conversation_id=state["conversation_id"],
        runtime_context=state["runtime_context"],
    )
    if decision.intent == "capability_help":
        return (
            AssistantMainMessageOut(
                intent="capability_help",
                message=format_capability_help(),
                agent_trace=trace,
                conversation_id=state["conversation_id"],
            ),
            decision,
            None,
        )
    if decision.intent == "general_chat":
        message_out = await main_agent_service._reply_general(
            message,
            trace,
            state.get("conversation_history", []),
        )
        return (
            AssistantMainMessageOut(
                intent=decision.intent,
                message=message_out,
                agent_trace=trace,
                conversation_id=state["conversation_id"],
            ),
            decision,
            None,
        )
    if decision.intent == "unknown":
        return (
            AssistantMainMessageOut(
                intent="unknown",
                message=_format_unknown_boundary_reply(message),
                agent_trace=trace,
                conversation_id=state["conversation_id"],
            ),
            decision,
            None,
        )

    tool_name = decision.tool_name or _tool_name_for_intent(decision.intent)
    if not tool_name:
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="handoff",
                status="skipped",
                summary="未找到可执行的已接入任务。",
            )
        )
        return (
            AssistantMainMessageOut(
                intent="unknown",
                message="我理解到你可能要执行一个业务动作，但这个动作还没有接入可执行工具。",
                agent_trace=trace,
                conversation_id=state["conversation_id"],
            ),
            decision,
            None,
        )

    if decision.intent == "stock_in":
        trace.append(
            AssistantAgentTraceStep(
                agent="main_agent",
                action="handoff",
                status="completed",
                summary="已将采购入库任务交给入库 Agent。",
                model=decision.model,
                tool=tool_name,
            )
        )
    tool_result = await main_agent_service.tool_gateway.execute(
        tool_name=tool_name,
        arguments=decision.arguments,
        request=tool_request,
    )
    if decision.intent != "stock_in":
        await main_agent_service._remember_tool_task_context(
            conversation_id=state["conversation_id"],
            decision=decision,
            tool_name=tool_name,
            tool_result=tool_result,
        )
        trace.append(
            AssistantAgentTraceStep(
                agent=f"{decision.intent}_agent",
                action=tool_name,
                status=_tool_trace_status(tool_result.status),
                summary=tool_result.message[:120],
                tool=tool_name,
            )
        )
        return (
            AssistantMainMessageOut(
                intent=decision.intent,
                message=tool_result.message,
                agent_trace=trace,
                draft_order=tool_result.draft_order,
                confirmation=_confirmation_from_tool_result(tool_name=tool_name, tool_result=tool_result),
                conversation_id=state["conversation_id"],
            ),
            decision,
            _tool_result_state(tool_name=tool_name, tool_result=tool_result),
        )

    stock_in_rows = len(tool_result.stock_in.rows) if tool_result.stock_in is not None else 0
    editable_draft = None
    if tool_result.stock_in_auto is not None and tool_result.stock_in_auto.status in {
        "waiting_for_vehicle_info",
        "waiting_for_supplier",
        "waiting_for_unit_cost",
        "waiting_for_confirmation",
    }:
        try:
            editable_draft = await main_agent_service.stock_in_agent.get_editable_stock_in_draft(
                state["conversation_id"]
            )
        except Exception:
            editable_draft = None
    trace.append(
        AssistantAgentTraceStep(
            agent="stock_in_agent",
            action="auto_stock_in",
            status=_tool_trace_status(tool_result.status),
            summary=(
                f"入库 Agent 已处理 {stock_in_rows} 张图片，"
                f"当前状态：{tool_result.stock_in_auto.status if tool_result.stock_in_auto else tool_result.status}。"
            ),
            tool=tool_name,
        )
    )
    return (
        AssistantMainMessageOut(
            intent="stock_in",
            message=_stock_in_editable_message(tool_result=tool_result, editable_draft=editable_draft),
            agent_trace=trace,
            stock_in=tool_result.stock_in,
            stock_in_auto=tool_result.stock_in_auto,
            editable_draft=editable_draft,
            confirmation=(
                None
                if editable_draft is not None
                else _confirmation_from_tool_result(tool_name=tool_name, tool_result=tool_result)
            ),
            conversation_id=state["conversation_id"],
        ),
        decision,
        _tool_result_state(tool_name=tool_name, tool_result=tool_result),
    )
