import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


AssistantIntent = Literal[
    "inventory_query",
    "product_query",
    "vehicle_status_query",
    "finance_query",
    "business_overview",
    "capability_help",
    "general_chat",
    "unknown",
]
AssistantTraceStatus = Literal["completed", "skipped", "failed"]


class AssistantPageContext(BaseModel):
    current_path: str | None = Field(None, max_length=300)
    page_title: str | None = Field(None, max_length=120)
    resource_type: str | None = Field(None, max_length=80)
    resource_id: str | None = Field(None, max_length=80)
    filters: dict[str, Any] = Field(default_factory=dict)


class AssistantAgentTraceStep(BaseModel):
    agent: str
    action: str
    status: AssistantTraceStatus
    summary: str
    tool: str | None = None
    model: str | None = None


class AssistantMainMessageOut(BaseModel):
    intent: AssistantIntent
    message: str
    conversation_id: str | None = None
    agent_trace: list[AssistantAgentTraceStep] = Field(default_factory=list)


class AssistantReplayToolCallOut(BaseModel):
    id: uuid.UUID
    tool_name: str | None = None
    module: str | None = None
    intent: str | None = None
    risk_level: str | None = None
    write: bool | None = None
    confirmation_mode: str | None = None
    requires_confirmation: bool | None = None
    input_schema: str | None = None
    output_schema: str | None = None
    service_method: str | None = None
    ai_auto_execute: bool | None = None
    tenant_scope_required: bool | None = None
    audit_resource_type: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    raw_arguments: dict[str, Any] = Field(default_factory=dict)
    normalized_arguments: dict[str, Any] = Field(default_factory=dict)
    final_arguments: dict[str, Any] = Field(default_factory=dict)
    normalization_applied: bool | None = None
    status: str | None = None
    result: dict[str, Any] = Field(default_factory=dict)
    summary: str | None = None
    created_at: datetime


class AssistantReplayRunOut(BaseModel):
    id: uuid.UUID
    conversation_id: str | None = None
    actor_name: str
    message: str | None = None
    intent: str | None = None
    tool_name: str | None = None
    model: str | None = None
    decision_summary: str | None = None
    response_summary: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    model_call: dict[str, Any] = Field(default_factory=dict)
    graph_trace: list[dict[str, Any]] = Field(default_factory=list)
    tool_result: dict[str, Any] | None = None
    tool_calls: list[AssistantReplayToolCallOut] = Field(default_factory=list)
    created_at: datetime


class AssistantReplayListResponse(BaseModel):
    total: int
    items: list[AssistantReplayRunOut]
