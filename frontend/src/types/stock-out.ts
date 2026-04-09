export type StockOutOrderStatus = "草稿" | "已出库" | "已作废";
export type StockOutType = "批发" | "零售" | "其他";
export type StockOutSpecialStatus = "无" | "部分退货" | "已退货" | "部分换货" | "已换货" | "部分退换" | "已退换";

export interface StockOutProductOption {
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
  tracked_stock: number;
  available_frame_numbers: string[];
  default_unit_price: string | null;
  available?: boolean;
  unavailable_reason?: string | null;
}

export interface StockOutOrderItemInput {
  sku_id: string;
  quantity: number;
  unit_price?: number;
  frame_numbers?: string[];
  remark?: string;
}

export interface StockOutOrderItem {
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
  unit_price: string;
  line_total: string;
  frame_numbers: string[];
  remark: string | null;
  sort_order: number;
  created_at: string;
}

export interface StockOutOrderSummary {
  id: string;
  order_no: string;
  status: StockOutOrderStatus;
  special_status: StockOutSpecialStatus;
  outbound_type: StockOutType;
  outbound_at: string;
  customer_name: string | null;
  handler_name: string | null;
  warehouse_name: string;
  remark: string | null;
  total_vehicle_types: number;
  total_quantity: number;
  total_amount: string;
  confirmed_at: string | null;
  voided_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface StockOutOrderDetail extends StockOutOrderSummary {
  items: StockOutOrderItem[];
}

export interface StockOutOrderListResponse {
  total: number;
  items: StockOutOrderSummary[];
}

export interface StockOutMeta {
  customers: string[];
  handlers: string[];
  warehouses: string[];
  outbound_types: StockOutType[];
  product_options: StockOutProductOption[];
}

export interface StockOutStats {
  today_confirmed_count: number;
  month_confirmed_quantity: number;
  draft_count: number;
  month_confirmed_amount: string;
}

export interface StockOutFilters {
  status: string;
  outbound_type: string;
  customer_name: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}
