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
  | "waiting_for_vehicle_info"
  | "waiting_for_supplier"
  | "waiting_for_unit_cost"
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
  | "finance_query"
  | "finance_detail_query"
  | "business_overview"
  | "product_query"
  | "knowledge_query"
  | "risk_boundary"
  | "product_create"
  | "warehouse_query"
  | "purchase_detail_query"
  | "sales_detail_query"
  | "inventory_risk_query"
  | "vehicle_status_query"
  | "document_status_query"
  | "counterparty_query"
  | "counterparty_create"
  | "receivable_payable_query"
  | "todo_query"
  | "purchase_order_draft"
  | "stock_out_draft"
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

export interface AssistantMainMessageResponse {
  intent: AssistantIntent;
  message: string;
  conversation_id: string | null;
  agent_trace: AssistantAgentTraceStep[];
  stock_in: AssistantStockInPrepareResponse | null;
  stock_in_auto: AssistantAutoStockInResponse | null;
}

export interface AssistantReplayToolCall {
  id: string;
  tool_name: string | null;
  intent: string | null;
  risk_level: string | null;
  write: boolean | null;
  arguments: Record<string, unknown>;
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
