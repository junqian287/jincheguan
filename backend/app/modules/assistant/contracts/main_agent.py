import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.assistant.contracts.stock_in_agent import (
    AssistantAutoStockInOut,
    AssistantStockInPrepareOut,
)
from app.modules.assistant.contracts.draft import AssistantEditableDraftOut


AssistantIntent = Literal[
    "stock_in",
    "inventory_query",
    "inventory_unit_transfer",
    "inventory_stocktake",
    "finance_query",
    "finance_detail_query",
    "business_overview",
    "product_query",
    "product_brand_query",
    "knowledge_query",
    "knowledge_create",
    "knowledge_delete",
    "file_upload_policy_query",
    "risk_boundary",
    "product_create",
    "product_update",
    "product_delete",
    "vehicle_type_order_query",
    "vehicle_type_order_update",
    "color_group_query",
    "color_group_create",
    "color_group_update",
    "color_group_delete",
    "warehouse_query",
    "warehouse_create",
    "warehouse_update",
    "warehouse_delete",
    "purchase_detail_query",
    "sales_detail_query",
    "inventory_risk_query",
    "vehicle_status_query",
    "vehicle_inspection_pending_query",
    "vehicle_inspection_task_query",
    "vehicle_inspection_task_create",
    "vehicle_inspection_cancel",
    "vehicle_inspection_result_update",
    "vehicle_inspection_result_revert",
    "vehicle_owner_bind",
    "vehicle_plate_update",
    "vehicle_plate_query",
    "vehicle_plate_schedule_update",
    "vehicle_plate_revert",
    "document_list_query",
    "document_status_query",
    "document_draft_delete",
    "counterparty_query",
    "counterparty_create",
    "counterparty_update",
    "counterparty_delete",
    "receivable_payable_query",
    "financial_statement_query",
    "financial_record_create",
    "financial_record_update",
    "financial_record_delete",
    "financial_record_pay",
    "account_query",
    "account_transaction_query",
    "account_create",
    "account_update",
    "account_adjust",
    "todo_query",
    "profile_query",
    "profile_update",
    "profile_password_update",
    "admin_user_query",
    "admin_user_create",
    "admin_user_update",
    "admin_user_password_reset",
    "admin_user_permission_update",
    "platform_company_query",
    "platform_company_create",
    "platform_company_update",
    "platform_company_admin_password_reset",
    "navigation_order_query",
    "navigation_order_update",
    "audit_log_query",
    "business_settings_query",
    "business_settings_update",
    "purchase_order_draft",
    "purchase_order_draft_update",
    "purchase_order_confirm",
    "stock_in_draft",
    "stock_in_draft_update",
    "stock_in_confirm",
    "purchase_order_mark_inbound",
    "purchase_return_draft",
    "purchase_return_draft_update",
    "purchase_return_confirm",
    "purchase_exchange_draft",
    "purchase_exchange_draft_update",
    "purchase_exchange_confirm",
    "sales_return_draft",
    "sales_return_draft_update",
    "sales_return_confirm",
    "sales_exchange_draft",
    "sales_exchange_draft_update",
    "sales_exchange_confirm",
    "stock_out_draft",
    "stock_out_draft_update",
    "stock_out_confirm",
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


class AssistantDraftOrderItemOut(BaseModel):
    id: str | None = None
    vehicle_name: str
    brand: str | None = None
    color: str | None = None
    quantity: int
    unit_price: str | None = None
    line_total: str | None = None
    frame_numbers: list[str] = Field(default_factory=list)
    remark: str | None = None


class AssistantDraftOrderOut(BaseModel):
    draft_type: Literal["stock_out"]
    operation: Literal["created", "updated"]
    order_id: str
    order_no: str
    status: str
    business_type: str | None = None
    customer_name: str | None = None
    warehouse_name: str | None = None
    total_quantity: int
    total_amount: str
    confirmable: bool = True
    edit_path: str
    items: list[AssistantDraftOrderItemOut] = Field(default_factory=list)


class AssistantConfirmationOut(BaseModel):
    type: str
    title: str
    summary: str
    risk_level: str | None = None
    items: list[dict[str, Any]] = Field(default_factory=list)
    confirm_action: str | None = None
    edit_url: str | None = None
    confirmable: bool = True


class AssistantMainMessageOut(BaseModel):
    intent: AssistantIntent
    message: str
    conversation_id: str | None = None
    agent_trace: list[AssistantAgentTraceStep] = Field(default_factory=list)
    stock_in: AssistantStockInPrepareOut | None = None
    stock_in_auto: AssistantAutoStockInOut | None = None
    draft_order: AssistantDraftOrderOut | None = None
    editable_draft: AssistantEditableDraftOut | None = None
    confirmation: AssistantConfirmationOut | None = None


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
