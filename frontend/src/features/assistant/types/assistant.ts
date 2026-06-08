import type { StockInUpsertPayload } from "@/features/procurement/stock-in/api/stock-in";

export type AssistantStockInRowStatus =
  | "matched"
  | "extraction_failed"
  | "vehicle_not_found"
  | "vehicle_ambiguous"
  | "color_not_found"
  | "duplicate_frame"
  | "invalid_frame"
  | "needs_review";

export interface AssistantVehicleCreatePrefill {
  brand: string | null;
  model_name: string | null;
  color: string | null;
  product_type: string;
  vehicle_category: "两轮车" | "三轮车" | null;
  vehicle_type: "休闲" | "三开" | "半棚" | "全棚" | null;
  cost_price: string | null;
}

export interface AssistantStockInCandidate {
  vehicle_id: string;
  brand: string;
  model_name: string;
  colors: string[];
}

export interface AssistantStockInPreparedRow {
  file_name: string;
  status: AssistantStockInRowStatus;
  raw_frame_number: string | null;
  frame_number: string | null;
  model_name: string | null;
  color: string | null;
  label_date: string | null;
  confidence: number | null;
  vehicle_id: string | null;
  sku_id: string | null;
  brand: string | null;
  vehicle_category: string | null;
  system_model_name: string | null;
  system_color: string | null;
  unit_cost: string | null;
  duplicate_order_no: string | null;
  warnings: string[];
  candidates: AssistantStockInCandidate[];
  create_vehicle_prefill: AssistantVehicleCreatePrefill | null;
}

export interface AssistantStockInPrepareResponse {
  message: string;
  rows: AssistantStockInPreparedRow[];
  draft_payload: StockInUpsertPayload;
  matched_count: number;
  issue_count: number;
  can_create_draft: boolean;
  can_confirm: boolean;
}

export type AssistantAutoStockInStatus =
  | "completed"
  | "draft_created"
  | "waiting_for_vehicle_info"
  | "waiting_for_supplier"
  | "waiting_for_unit_cost"
  | "waiting_for_confirmation"
  | "failed";

export interface AssistantAutoStockInRecord {
  model_name: string;
  color: string | null;
  frame_number: string;
  unit_cost: string;
}

export interface AssistantAutoStockInIssue {
  file_name: string;
  reason: string;
  model_name: string | null;
  color: string | null;
  frame_number: string | null;
}

export interface AssistantAutoStockInResponse {
  status: AssistantAutoStockInStatus;
  message: string;
  order_id: string | null;
  order_no: string | null;
  records: AssistantAutoStockInRecord[];
  issues: AssistantAutoStockInIssue[];
}

export type AssistantIntent =
  | "stock_in"
  | "inventory_query"
  | "inventory_unit_transfer"
  | "inventory_stocktake"
  | "finance_query"
  | "finance_detail_query"
  | "business_overview"
  | "product_query"
  | "product_brand_query"
  | "knowledge_query"
  | "knowledge_create"
  | "knowledge_delete"
  | "file_upload_policy_query"
  | "risk_boundary"
  | "product_create"
  | "product_update"
  | "product_delete"
  | "vehicle_type_order_query"
  | "vehicle_type_order_update"
  | "color_group_query"
  | "color_group_create"
  | "color_group_update"
  | "color_group_delete"
  | "warehouse_query"
  | "warehouse_create"
  | "warehouse_update"
  | "warehouse_delete"
  | "purchase_detail_query"
  | "sales_detail_query"
  | "inventory_risk_query"
  | "vehicle_status_query"
  | "vehicle_inspection_pending_query"
  | "vehicle_inspection_task_query"
  | "vehicle_inspection_task_create"
  | "vehicle_inspection_cancel"
  | "vehicle_inspection_result_update"
  | "vehicle_inspection_result_revert"
  | "vehicle_owner_bind"
  | "vehicle_plate_query"
  | "vehicle_plate_update"
  | "vehicle_plate_schedule_update"
  | "vehicle_plate_revert"
  | "document_list_query"
  | "document_status_query"
  | "document_draft_delete"
  | "counterparty_query"
  | "counterparty_create"
  | "counterparty_update"
  | "counterparty_delete"
  | "receivable_payable_query"
  | "financial_statement_query"
  | "financial_record_create"
  | "financial_record_update"
  | "financial_record_delete"
  | "financial_record_pay"
  | "account_query"
  | "account_transaction_query"
  | "account_create"
  | "account_update"
  | "account_adjust"
  | "todo_query"
  | "profile_query"
  | "profile_update"
  | "profile_password_update"
  | "admin_user_query"
  | "admin_user_create"
  | "admin_user_update"
  | "admin_user_password_reset"
  | "admin_user_permission_update"
  | "platform_company_query"
  | "platform_company_create"
  | "platform_company_update"
  | "platform_company_admin_password_reset"
  | "navigation_order_query"
  | "navigation_order_update"
  | "audit_log_query"
  | "business_settings_query"
  | "business_settings_update"
  | "purchase_order_draft"
  | "purchase_order_draft_update"
  | "purchase_order_confirm"
  | "stock_in_draft"
  | "stock_in_draft_update"
  | "stock_in_confirm"
  | "purchase_order_mark_inbound"
  | "purchase_return_draft"
  | "purchase_return_draft_update"
  | "purchase_return_confirm"
  | "purchase_exchange_draft"
  | "purchase_exchange_draft_update"
  | "purchase_exchange_confirm"
  | "sales_return_draft"
  | "sales_return_draft_update"
  | "sales_return_confirm"
  | "sales_exchange_draft"
  | "sales_exchange_draft_update"
  | "sales_exchange_confirm"
  | "stock_out_draft"
  | "stock_out_draft_update"
  | "stock_out_confirm"
  | "capability_help"
  | "general_chat"
  | "unknown";

export interface AssistantPageContext {
  current_path?: string | null;
  page_title?: string | null;
  resource_type?: string | null;
  resource_id?: string | null;
  filters?: Record<string, unknown>;
}

export interface AssistantAgentTraceStep {
  agent: string;
  action: string;
  status: "completed" | "skipped" | "failed";
  summary: string;
  tool: string | null;
  model: string | null;
}

export interface AssistantDraftOrderItem {
  id: string | null;
  vehicle_name: string;
  brand: string | null;
  color: string | null;
  quantity: number;
  unit_price: string | null;
  line_total: string | null;
  frame_numbers: string[];
  remark: string | null;
}

export interface AssistantDraftOrder {
  draft_type: "stock_out";
  operation: "created" | "updated";
  order_id: string;
  order_no: string;
  status: string;
  business_type: string | null;
  customer_name: string | null;
  warehouse_name: string | null;
  total_quantity: number;
  total_amount: string;
  confirmable: boolean;
  edit_path: string;
  items: AssistantDraftOrderItem[];
}

export interface AssistantConfirmation {
  type: string;
  title: string;
  summary: string;
  risk_level: string | null;
  items: Array<Record<string, unknown>>;
  confirm_action: string | null;
  edit_url: string | null;
  confirmable: boolean;
}

export interface AssistantDraftField {
  key: string;
  label: string;
  field_type: "text" | "number" | "select" | "rows" | "readonly";
  required: boolean;
  options: string[];
  editable: boolean;
}

export interface AssistantDraftValidationError {
  field: string;
  message: string;
  row_index: number | null;
}

export type AssistantEditableDraftStatus =
  | "waiting_for_vehicle_info"
  | "waiting_for_supplier"
  | "waiting_for_unit_cost"
  | "waiting_for_confirmation"
  | "draft_created"
  | "cancelled"
  | "unsupported";

export interface AssistantStockInDraftRowPatch {
  row_index: number;
  model_name?: string | null;
  brand?: string | null;
  color?: string | null;
  frame_number?: string | null;
  vehicle_category?: "两轮车" | "三轮车" | null;
  vehicle_type?: "休闲" | "三开" | "半棚" | "全棚" | null;
  unit_cost?: number | null;
}

export interface AssistantDraftUpdatePayload {
  version: string;
  supplier_name?: string | null;
  warehouse_name?: string | null;
  rows?: AssistantStockInDraftRowPatch[];
}

export interface AssistantEditableDraft {
  draft_id: string;
  action_id: string;
  action_type: string;
  company_id: string;
  owner_user_id: string;
  created_by_user_id: string | null;
  status: AssistantEditableDraftStatus;
  version: string;
  editable_fields: AssistantDraftField[];
  validation_errors: AssistantDraftValidationError[];
  display_summary: string;
  submit_payload: Record<string, unknown>;
  stock_in: AssistantStockInPrepareResponse | null;
  unsupported_reason: string | null;
}

export interface AssistantDraftActionResponse {
  message: string;
  draft: AssistantEditableDraft | null;
  stock_in_auto: Record<string, unknown> | null;
}

export interface AssistantMainMessageResponse {
  intent: AssistantIntent;
  message: string;
  conversation_id: string | null;
  agent_trace: AssistantAgentTraceStep[];
  stock_in: AssistantStockInPrepareResponse | null;
  stock_in_auto: AssistantAutoStockInResponse | null;
  draft_order: AssistantDraftOrder | null;
  editable_draft: AssistantEditableDraft | null;
  confirmation: AssistantConfirmation | null;
}

export interface AssistantReplayToolCall {
  id: string;
  tool_name: string | null;
  module: string | null;
  intent: string | null;
  risk_level: string | null;
  write: boolean | null;
  confirmation_mode: string | null;
  requires_confirmation: boolean | null;
  input_schema: string | null;
  output_schema: string | null;
  service_method: string | null;
  ai_auto_execute: boolean | null;
  tenant_scope_required: boolean | null;
  audit_resource_type: string | null;
  arguments: Record<string, unknown>;
  raw_arguments: Record<string, unknown>;
  normalized_arguments: Record<string, unknown>;
  final_arguments: Record<string, unknown>;
  normalization_applied: boolean | null;
  status: string | null;
  result: Record<string, unknown>;
  summary: string | null;
  created_at: string;
}

export interface AssistantReplayRun {
  id: string;
  conversation_id: string | null;
  actor_name: string;
  message: string | null;
  intent: string | null;
  tool_name: string | null;
  model: string | null;
  decision_summary: string | null;
  response_summary: string | null;
  context: Record<string, unknown>;
  model_call: Record<string, unknown>;
  graph_trace: Array<Record<string, unknown>>;
  tool_result: Record<string, unknown> | null;
  tool_calls: AssistantReplayToolCall[];
  created_at: string;
}

export interface AssistantReplayListResponse {
  total: number;
  items: AssistantReplayRun[];
}

export interface AssistantKnowledgeArticle {
  key: string;
  title: string;
  content: string;
  tags: string[];
  source: string;
}

export interface AssistantKnowledgeListResponse {
  items: AssistantKnowledgeArticle[];
}

export interface AssistantKnowledgeUpsertPayload {
  key?: string | null;
  title: string;
  content: string;
  tags?: string[];
}
