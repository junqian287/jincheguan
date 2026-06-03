from __future__ import annotations

from typing import Any, TypedDict

from app.modules.assistant.contracts.main_agent import AssistantMainMessageOut, AssistantPageContext
from app.modules.assistant.application.stock_in_agent_service import UploadedAssistantImage


class AssistantGraphState(TypedDict, total=False):
    conversation_id: str
    user_message: str
    images: list[UploadedAssistantImage]
    supplier_name: str | None
    warehouse_name: str | None
    page_context: AssistantPageContext | None
    user_id: str
    owner_user_id: str

    conversation_history: list[Any]
    active_task_context: Any | None
    runtime_context: Any
    effective_supplier_name: str | None
    effective_warehouse_name: str | None
    has_active_stock_in_context: bool
    decision: Any
    intent: str | None
    tool_name: str | None
    arguments: dict[str, Any]
    missing_fields: list[str]
    missing_fields_status: str | None
    missing_fields_message: str | None
    boundary_result: str | None
    capability_result: str | None
    business_subgraph_key: str | None
    business_subgraph_name: str | None
    forced_risk_boundary_reply: str | None
    forced_boundary_reply: str | None
    capability_help_reply: str | None
    requires_confirmation: bool
    confirmation_status: str | None
    tool_policy_write: bool | None
    tool_policy_risk_level: str | None
    tool_result: dict[str, Any] | None
    final_message: str | None
    response: AssistantMainMessageOut
    agent_trace: list[Any]
    graph_trace: list[dict[str, Any]]
