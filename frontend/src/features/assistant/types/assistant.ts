export type AssistantIntent =
  | "inventory_query"
  | "product_query"
  | "vehicle_status_query"
  | "finance_query"
  | "business_overview"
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
