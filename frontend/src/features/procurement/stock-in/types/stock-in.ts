export type StockInOrderStatus = "草稿" | "待审核" | "已驳回" | "已入库" | "已作废";
export type StockInProductType = "整车" | "电池" | "配件";

export interface StockInProductOption {
  sku_id: string;
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
  product_type: StockInProductType;
  requires_frame_tracking: boolean;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  compatible_model: string | null;
  color: string | null;
  current_stock: number;
  default_unit_cost: string | null;
  available?: boolean;
  unavailable_reason?: string | null;
}

export interface StockInVehicleOption {
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
  product_type: StockInProductType;
  requires_frame_tracking: boolean;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  compatible_model: string | null;
  default_unit_cost: string | null;
  available?: boolean;
  unavailable_reason?: string | null;
}

export interface StockInOrderItemInput {
  sku_id: string;
  quantity: number;
  unit_cost?: number;
  frame_numbers?: string[];
}

export interface StockInOrderItem {
  id: string;
  vehicle_id: string;
  sku_id: string;
  vehicle_name: string;
  brand: string;
  product_type: StockInProductType;
  requires_frame_tracking: boolean;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  sku_color: string | null;
  quantity: number;
  unit_cost: string | null;
  line_total: string | null;
  frame_numbers: string[];
  sort_order: number;
  created_at: string;
}

export interface StockInOrderSummary {
  id: string;
  order_no: string;
  status: StockInOrderStatus;
  inbound_at: string;
  supplier_name: string | null;
  handler_name: string | null;
  warehouse_name: string;
  total_vehicle_types: number;
  total_quantity: number;
  total_amount: string | null;
  confirmed_at: string | null;
  voided_at: string | null;
  submitted_at: string | null;
  reviewed_at: string | null;
  reviewer_name: string | null;
  reject_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface StockInOrderDetail extends StockInOrderSummary {
  items: StockInOrderItem[];
}

export interface StockInOrderListResponse {
  total: number;
  items: StockInOrderSummary[];
}

export interface StockInMeta {
  suppliers: string[];
  handlers: string[];
  warehouses: string[];
  product_options: StockInProductOption[];
}

export interface StockInStats {
  today_confirmed_count: number;
  month_confirmed_quantity: number;
  draft_count: number;
  pending_approval_count: number;
  month_confirmed_amount: string | null;
}

export interface StockInVinOcrResult {
  provider: string;
  request_id: string | null;
  raw_vin: string | null;
  normalized_vin: string | null;
  confidence: number | null;
  is_duplicate: boolean;
  duplicate_order_no: string | null;
  can_apply: boolean;
  needs_review: boolean;
  warnings: string[];
  assistant_result: StockInVinOcrAssistResult | null;
}

export interface StockInVinOcrAssistResult {
  provider: string;
  model: string | null;
  request_id: string | null;
  raw_text: string | null;
  suggested_vin: string | null;
  normalized_vin: string | null;
  confidence: number | null;
  is_duplicate: boolean;
  duplicate_order_no: string | null;
  can_apply: boolean;
  needs_review: boolean;
  warnings: string[];
}

export type MobileLabelRecognitionStatus =
  | "matched"
  | "needs_confirm"
  | "needs_create"
  | "duplicate_frame"
  | "invalid_image"
  | "no_text";

export interface MobileLabelFields {
  brand: string | null;
  model_name: string | null;
  color: string | null;
  frame_number: string | null;
}

export interface MobileLabelConfidence {
  brand: number | null;
  model_name: number | null;
  color: number | null;
  frame_number: number | null;
}

export interface MobileLabelProductMatch {
  vehicle_id: string;
  sku_id: string;
  brand: string;
  model_name: string;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  color: string | null;
  default_unit_cost: string | null;
}

export interface MobileLabelRecognizeResult {
  provider: string;
  model: string | null;
  request_id: string | null;
  status: MobileLabelRecognitionStatus;
  raw_text: string | null;
  fields: MobileLabelFields;
  confidence: MobileLabelConfidence;
  corrections: string[];
  matched_product: MobileLabelProductMatch | null;
  candidates: MobileLabelProductMatch[];
  warnings: string[];
}

export interface MobileLabelCreateProductPayload {
  brand: string;
  model_name: string;
  vehicle_category: "两轮车" | "三轮车";
  vehicle_type?: "休闲" | "三开" | "半棚" | "全棚" | null;
  battery_spec?: string | null;
  motor_power?: string | number | null;
  color: string;
  cost_price?: string | number | null;
}

export interface StockInFilters {
  status: string;
  supplier_name: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}
