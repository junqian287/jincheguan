export type SalesExchangeOrderStatus = "草稿" | "已完成" | "已作废";

export interface SalesExchangeProductOption {
  sku_id: string;
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
  color: string | null;
  current_stock: number;
  available_frame_numbers: string[];
}

export interface SalesExchangeVehicleOption {
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
}

export interface SalesExchangeFrameOptions {
  sku_id: string;
  available_frame_numbers: string[];
}

export interface SalesExchangeOrderItemInput {
  from_sku_id: string;
  to_sku_id: string;
  quantity: number;
  frame_numbers: string[];
  to_frame_numbers: string[];
  difference_amount: number;
  remark?: string;
}

export interface SalesExchangeOrderItem {
  id: string;
  from_vehicle_id: string;
  from_sku_id: string;
  from_vehicle_name: string;
  from_sku_color: string | null;
  to_vehicle_id: string;
  to_sku_id: string;
  to_vehicle_name: string;
  to_sku_color: string | null;
  quantity: number;
  frame_numbers: string[];
  to_frame_numbers: string[];
  difference_amount: string;
  remark: string | null;
  sort_order: number;
  created_at: string;
}

export interface SalesExchangeOrderSummary {
  id: string;
  order_no: string;
  status: SalesExchangeOrderStatus;
  business_type: "零售" | "批发";
  exchange_at: string;
  source_stock_out_order_id: string | null;
  source_stock_out_order_no: string | null;
  customer_name: string | null;
  handler_name: string | null;
  warehouse_name: string;
  remark: string | null;
  total_items: number;
  total_quantity: number;
  total_difference_amount: string;
  confirmed_at: string | null;
  voided_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SalesExchangeOrderDetail extends SalesExchangeOrderSummary {
  items: SalesExchangeOrderItem[];
}

export interface SalesExchangeOrderListResponse {
  total: number;
  items: SalesExchangeOrderSummary[];
}

export interface SalesExchangeMeta {
  customers: string[];
  handlers: string[];
  warehouses: string[];
  product_options: SalesExchangeProductOption[];
}

export interface SalesExchangeStats {
  today_exchange_count: number;
  month_exchange_quantity: number;
  draft_count: number;
  month_difference_amount: string;
}

export interface SalesExchangeFilters {
  status: string;
  customer_name: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}
