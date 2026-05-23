import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.assistant.contracts.stock_in_agent import (
    AssistantAutoStockInOut,
    AssistantStockInPrepareOut,
)


AssistantIntent = Literal[
    "stock_in",
    "inventory_query",
    "finance_query",
    "finance_detail_query",
    "business_overview",
    "product_query",
    "knowledge_query",
    "risk_boundary",
    "product_create",
    "warehouse_query",
    "purchase_detail_query",
    "sales_detail_query",
    "inventory_risk_query",
    "vehicle_status_query",
    "document_status_query",
    "counterparty_query",
    "counterparty_create",
    "receivable_payable_query",
    "todo_query",
    "purchase_order_draft",
    "stock_out_draft",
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
    stock_in: AssistantStockInPrepareOut | None = None
    stock_in_auto: AssistantAutoStockInOut | None = None


class AssistantReplayToolCallOut(BaseModel):
    id: uuid.UUID
    tool_name: str | None = None
    intent: str | None = None
    risk_level: str | None = None
    write: bool | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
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
    tool_calls: list[AssistantReplayToolCallOut] = Field(default_factory=list)
    created_at: datetime


class AssistantReplayListResponse(BaseModel):
    total: int
    items: list[AssistantReplayRunOut]
