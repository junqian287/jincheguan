export type StockInOrderStatus = "草稿" | "已入库" | "已作废";

export interface StockInAttachment {
  object_key: string;
  access_url: string;
  file_name: string;
  content_type: string | null;
  file_size: number | null;
}

export interface StockInProductOption {
  sku_id: string;
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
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
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  default_unit_cost: string | null;
  available?: boolean;
  unavailable_reason?: string | null;
}

export interface StockInOrderItemInput {
  sku_id: string;
  quantity: number;
  unit_cost?: number;
  frame_numbers?: string[];
  remark?: string;
}

export interface StockInOrderItem {
  id: string;
  vehicle_id: string;
  sku_id: string;
  vehicle_name: string;
  brand: string;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  sku_color: string | null;
  quantity: number;
  unit_cost: string;
  line_total: string;
  frame_numbers: string[];
  remark: string | null;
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
  remark: string | null;
  attachments: StockInAttachment[];
  total_vehicle_types: number;
  total_quantity: number;
  total_amount: string;
  confirmed_at: string | null;
  voided_at: string | null;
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
  month_confirmed_amount: string;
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
