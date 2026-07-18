export type PurchaseExchangeOrderStatus = "草稿" | "已完成" | "已作废";

export interface PurchaseExchangeProductOption {
  sku_id: string;
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
  color: string | null;
  current_stock: number;
}

export interface PurchaseExchangeVehicleOption {
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
}

export interface PurchaseExchangeSourceStockInOrder {
  id: string;
  order_no: string;
  inbound_at: string;
  supplier_name: string | null;
  warehouse_name: string;
  total_quantity: number;
  total_amount: string | null;
}

export interface PurchaseExchangeSourceItem extends PurchaseExchangeProductOption {
  source_quantity: number;
  available_quantity: number;
  unit_cost: string | null;
  available_frame_numbers: string[];
}

export interface PurchaseExchangeSourceDetail extends PurchaseExchangeSourceStockInOrder {
  items: PurchaseExchangeSourceItem[];
}

export interface PurchaseExchangeOrderItemInput {
  from_sku_id: string;
  to_sku_id: string;
  quantity: number;
  frame_numbers: string[];
  to_frame_numbers: string[];
  difference_amount: number;
  remark?: string;
}

export interface PurchaseExchangeOrderItem {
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

export interface PurchaseExchangeOrderSummary {
  id: string;
  order_no: string;
  status: PurchaseExchangeOrderStatus;
  exchange_at: string;
  supplier_name: string | null;
  source_stock_in_order_id: string | null;
  source_stock_in_order_no: string | null;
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

export interface PurchaseExchangeOrderDetail extends PurchaseExchangeOrderSummary {
  items: PurchaseExchangeOrderItem[];
}

export interface PurchaseExchangeOrderListResponse {
  total: number;
  items: PurchaseExchangeOrderSummary[];
}

export interface PurchaseExchangeMeta {
  suppliers: string[];
  handlers: string[];
  warehouses: string[];
  product_options: PurchaseExchangeProductOption[];
}

export interface PurchaseExchangeStats {
  today_exchange_count: number;
  month_exchange_quantity: number;
  draft_count: number;
  month_difference_amount: string;
}

export interface PurchaseExchangeFilters {
  status: string;
  supplier_name: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}
