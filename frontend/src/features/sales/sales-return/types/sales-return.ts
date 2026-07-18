export type SalesReturnOrderStatus = "草稿" | "已退货" | "已作废";
export type SalesReturnSourceOrderType = "stock_out" | "sales_exchange";

export interface SalesReturnProductOption {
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
}

export interface SalesReturnSourceOrderOption {
  items: Array<{
    vehicle_id: string;
    sku_id: string;
    vehicle_name: string;
    sku_color: string | null;
    label: string;
    unit_price: string;
    frame_numbers: string[];
  }>;
  id: string;
  order_no: string;
  outbound_at: string;
  total_quantity: number;
  total_amount: string;
  special_status: string;
}

export interface SalesReturnOrderItemInput {
  sku_id: string;
  quantity: number;
  unit_price?: number;
  frame_numbers?: string[];
  remark?: string;
}

export interface SalesReturnOrderItem {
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

export interface SalesReturnOrderSummary {
  id: string;
  order_no: string;
  status: SalesReturnOrderStatus;
  business_type: "零售" | "批发";
  return_at: string;
  source_order_type: SalesReturnSourceOrderType;
  source_order_id: string | null;
  source_order_no: string | null;
  source_stock_out_order_id: string | null;
  source_stock_out_order_no: string | null;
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

export interface SalesReturnOrderDetail extends SalesReturnOrderSummary {
  items: SalesReturnOrderItem[];
}

export interface SalesReturnOrderListResponse {
  total: number;
  items: SalesReturnOrderSummary[];
}

export interface SalesReturnMeta {
  customers: string[];
  handlers: string[];
  warehouses: string[];
  product_options: SalesReturnProductOption[];
  returnable_orders: SalesReturnSourceOrderOption[];
}

export interface SalesReturnStats {
  today_return_count: number;
  month_return_quantity: number;
  draft_count: number;
  month_return_amount: string;
}

export interface SalesReturnFilters {
  status: string;
  customer_name: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}
