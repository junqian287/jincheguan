export type VehicleStatusStepKey =
  | "payment"
  | "profile"
  | "inspection_dispatch"
  | "inspection_return"
  | "plate_selection"
  | "completion";

export type VehicleStatusStepState = "done" | "current" | "issue" | "pending" | "skipped";
export type VehicleStatusTone = "success" | "warning" | "danger" | "muted";

export interface VehicleStatusStep {
  key: VehicleStatusStepKey;
  label: string;
  state: VehicleStatusStepState;
  tone: VehicleStatusTone;
  summary: string;
  detail: string | null;
}

export interface VehicleStatusPaymentContext {
  financial_record_id: string | null;
  financial_record_no: string | null;
  reference_amount: string;
  received_amount: string;
  unsettled_amount: string;
  status: string;
}

export interface VehicleStatusProfileContext {
  owner_counterparty_id: string | null;
  owner_name: string | null;
  phone: string | null;
  id_card_front_key: string | null;
  id_card_front_url: string | null;
  id_card_back_key: string | null;
  id_card_back_url: string | null;
  missing_fields: string[];
}

export interface VehicleStatusInspectionContext {
  needs_inspection: boolean;
  inspection_status: string;
  current_task_id: string | null;
  latest_task_id: string | null;
  latest_task_no: string | null;
  latest_task_status: string | null;
  scheduled_at: string | null;
  inspection_site_id: string | null;
  inspector_id: string | null;
  latest_result: string | null;
  latest_result_remark: string | null;
}

export interface VehicleStatusPlateContext {
  needs_plate: boolean;
  plate_status: string;
  plate_number: string | null;
  plate_selection_scheduled_at: string | null;
  plate_selection_site_id: string | null;
}

export interface VehicleStatusCompletionContext {
  blocking_reasons: string[];
}

export interface VehicleStatusRow {
  frame_number: string;
  vehicle_name: string | null;
  sku_color: string | null;
  customer_name: string | null;
  outbound_order_id: string | null;
  outbound_order_no: string | null;
  outbound_at: string | null;
  plate_selection_scheduled_at: string | null;
  plate_selection_site_id: string | null;
  current_step_key: VehicleStatusStepKey | null;
  overall_tone: VehicleStatusTone;
  steps: VehicleStatusStep[];
  payment: VehicleStatusPaymentContext;
  profile: VehicleStatusProfileContext;
  inspection: VehicleStatusInspectionContext;
  plate: VehicleStatusPlateContext;
  completion: VehicleStatusCompletionContext;
}

export interface VehicleStatusListResponse {
  total: number;
  items: VehicleStatusRow[];
}

export interface VehicleStatusFilters {
  search: string;
}
