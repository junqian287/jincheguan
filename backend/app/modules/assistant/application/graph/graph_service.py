from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.graph.nodes.boundary import (
    evaluate_business_boundary,
    evaluate_capability_boundary,
)
from app.modules.assistant.application.graph.nodes.confirmation import confirmation_gate_update
from app.modules.assistant.application.graph.nodes.context import load_context_update, resolve_context_update
from app.modules.assistant.application.graph.nodes.execution import execute_tool_update
from app.modules.assistant.application.graph.nodes.intent import intent_router_update
from app.modules.assistant.application.graph.nodes.missing_fields import (
    check_missing_fields_update,
    prompt_missing_fields_update,
)
from app.modules.assistant.application.graph.nodes.response import (
    final_response_update,
    record_trace_update,
    result_formatter_update,
)
from app.modules.assistant.application.graph.nodes.slot_fill import (
    clear_active_task_update,
    repair_business_intent_update,
    resume_pending_fields_update,
)
from app.modules.assistant.application.graph.nodes.subgraph import (
    business_subgraph_router_update,
    contextual_enrichment_update,
)
from app.modules.assistant.application.graph.state import AssistantGraphState
from app.modules.assistant.application.main_agent_service import (
    MainAgentService,
    _normalize_or_create_conversation_id,
)
from app.modules.assistant.application.stock_in_agent_service import UploadedAssistantImage
from app.modules.assistant.contracts.main_agent import AssistantMainMessageOut, AssistantPageContext
from app.modules.identity.domain.user import User


class AssistantLangGraphService:
    """LangGraph orchestration entry for all assistant messages.

    LangGraph owns the assistant workflow state. Real business execution still
    goes through the existing Tool Gateway and business services.
    """

    def __init__(
        self,
        db: AsyncSession,
        current_user: User,
        *,
        main_agent_service: MainAgentService | None = None,
    ) -> None:
        self.db = db
        self.current_user = current_user
        self.main_agent_service = main_agent_service or MainAgentService(db, current_user)
        self._graph = self._build_graph()

    async def dispatch_message(
        self,
        *,
        message: str | None,
        images: list[UploadedAssistantImage],
        supplier_name: str | None,
        warehouse_name: str | None,
        conversation_id: str | None = None,
        page_context: AssistantPageContext | None = None,
    ) -> AssistantMainMessageOut:
        initial_state: AssistantGraphState = {
            "conversation_id": _normalize_or_create_conversation_id(conversation_id),
            "user_message": (message or "").strip(),
            "images": images,
            "supplier_name": supplier_name,
            "warehouse_name": warehouse_name,
            "page_context": page_context,
            "user_id": str(self.current_user.id),
            "owner_user_id": str(self.current_user.scope_owner_user_id),
            "intent": None,
            "tool_name": None,
            "arguments": {},
            "missing_fields": [],
            "missing_fields_status": None,
            "missing_fields_message": None,
            "boundary_result": None,
            "capability_result": None,
            "business_subgraph_key": None,
            "business_subgraph_name": None,
            "requires_confirmation": False,
            "confirmation_status": None,
            "tool_policy_write": None,
            "tool_policy_risk_level": None,
            "tool_result": None,
            "final_message": None,
            "agent_trace": [],
            "graph_trace": [],
        }
        result = await self._graph.ainvoke(initial_state)
        response = result.get("response")
        if not isinstance(response, AssistantMainMessageOut):
            raise RuntimeError("assistant LangGraph did not produce a response")
        return response

    def _build_graph(self):
        graph = StateGraph(AssistantGraphState)
        graph.add_node("load_context", self._load_context)
        graph.add_node("business_boundary", self._business_boundary)
        graph.add_node("capability_boundary", self._capability_boundary)
        graph.add_node("intent_router", self._intent_router)
        graph.add_node("context_resolver", self._context_resolver)
        graph.add_node("resume_pending_fields", self._resume_pending_fields)
        graph.add_node("business_intent_repair", self._business_intent_repair)
        graph.add_node("active_task_cleanup", self._active_task_cleanup)
        graph.add_node("business_subgraph_router", self._business_subgraph_router)
        graph.add_node("contextual_enrichment", self._contextual_enrichment)
        graph.add_node("missing_fields", self._missing_fields)
        graph.add_node("missing_field_prompt", self._missing_field_prompt)
        graph.add_node("confirmation_gate", self._confirmation_gate)
        graph.add_node("tool_execute", self._tool_execute)
        graph.add_node("result_formatter", self._result_formatter)
        graph.add_node("final_response", self._final_response)
        graph.add_node("record_trace", self._record_trace)

        graph.add_edge(START, "load_context")
        graph.add_edge("load_context", "business_boundary")
        graph.add_edge("business_boundary", "capability_boundary")
        graph.add_edge("capability_boundary", "intent_router")
        graph.add_edge("intent_router", "context_resolver")
        graph.add_edge("context_resolver", "resume_pending_fields")
        graph.add_edge("resume_pending_fields", "business_intent_repair")
        graph.add_edge("business_intent_repair", "active_task_cleanup")
        graph.add_edge("active_task_cleanup", "business_subgraph_router")
        graph.add_edge("business_subgraph_router", "contextual_enrichment")
        graph.add_edge("contextual_enrichment", "missing_fields")
        graph.add_edge("missing_fields", "missing_field_prompt")
        graph.add_edge("missing_field_prompt", "confirmation_gate")
        graph.add_edge("confirmation_gate", "tool_execute")
        graph.add_edge("tool_execute", "result_formatter")
        graph.add_edge("result_formatter", "final_response")
        graph.add_edge("final_response", "record_trace")
        graph.add_edge("record_trace", END)
        return graph.compile()

    async def _load_context(self, state: AssistantGraphState) -> dict[str, Any]:
        return await load_context_update(
            main_agent_service=self.main_agent_service,
            current_user=self.current_user,
            state=state,
        )

    async def _business_boundary(self, state: AssistantGraphState) -> dict[str, Any]:
        return evaluate_business_boundary(state)

    async def _capability_boundary(self, state: AssistantGraphState) -> dict[str, Any]:
        return evaluate_capability_boundary(state)

    async def _intent_router(self, state: AssistantGraphState) -> dict[str, Any]:
        return await intent_router_update(main_agent_service=self.main_agent_service, state=state)

    async def _context_resolver(self, state: AssistantGraphState) -> dict[str, Any]:
        return resolve_context_update(state)

    async def _resume_pending_fields(self, state: AssistantGraphState) -> dict[str, Any]:
        return resume_pending_fields_update(state)

    async def _business_intent_repair(self, state: AssistantGraphState) -> dict[str, Any]:
        return repair_business_intent_update(state)

    async def _active_task_cleanup(self, state: AssistantGraphState) -> dict[str, Any]:
        return await clear_active_task_update(main_agent_service=self.main_agent_service, state=state)

    async def _business_subgraph_router(self, state: AssistantGraphState) -> dict[str, Any]:
        return business_subgraph_router_update(state)

    async def _contextual_enrichment(self, state: AssistantGraphState) -> dict[str, Any]:
        return await contextual_enrichment_update(main_agent_service=self.main_agent_service, state=state)

    async def _missing_fields(self, state: AssistantGraphState) -> dict[str, Any]:
        return await check_missing_fields_update(main_agent_service=self.main_agent_service, state=state)

    async def _missing_field_prompt(self, state: AssistantGraphState) -> dict[str, Any]:
        return prompt_missing_fields_update(state)

    async def _confirmation_gate(self, state: AssistantGraphState) -> dict[str, Any]:
        return confirmation_gate_update(state, tool_gateway=self.main_agent_service.tool_gateway)

    async def _tool_execute(self, state: AssistantGraphState) -> dict[str, Any]:
        return await execute_tool_update(main_agent_service=self.main_agent_service, state=state)

    async def _result_formatter(self, state: AssistantGraphState) -> dict[str, Any]:
        return result_formatter_update(state)

    async def _final_response(self, state: AssistantGraphState) -> dict[str, Any]:
        return await final_response_update(main_agent_service=self.main_agent_service, state=state)

    async def _record_trace(self, state: AssistantGraphState) -> dict[str, Any]:
        return record_trace_update(state)
