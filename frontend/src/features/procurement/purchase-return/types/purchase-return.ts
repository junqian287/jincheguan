export type PurchaseReturnOrderStatus = "草稿" | "已退货" | "已作废";

export interface PurchaseReturnProductOption {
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
}

export interface PurchaseReturnVehicleOption {
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  default_unit_cost: string | null;
}

export interface PurchaseReturnSourceStockInOrder {
  id: string;
  order_no: string;
  inbound_at: string;
  supplier_name: string | null;
  warehouse_name: string;
  total_quantity: number;
  total_amount: string | null;
}

export interface PurchaseReturnSourceItem extends PurchaseReturnProductOption {
  source_quantity: number;
  available_quantity: number;
  unit_cost: string | null;
  available_frame_numbers: string[];
}

export interface PurchaseReturnSourceDetail extends PurchaseReturnSourceStockInOrder {
  items: PurchaseReturnSourceItem[];
}

export interface PurchaseReturnOrderItemInput {
  sku_id: string;
  quantity: number;
  unit_cost?: number;
  frame_numbers?: string[];
  remark?: string;
}

export interface PurchaseReturnOrderItem {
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

export interface PurchaseReturnOrderSummary {
  id: string;
  order_no: string;
  status: PurchaseReturnOrderStatus;
  return_at: string;
  supplier_name: string | null;
  source_stock_in_order_id: string | null;
  source_stock_in_order_no: string | null;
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

export interface PurchaseReturnOrderDetail extends PurchaseReturnOrderSummary {
  items: PurchaseReturnOrderItem[];
}

export interface PurchaseReturnOrderListResponse {
  total: number;
  items: PurchaseReturnOrderSummary[];
}

export interface PurchaseReturnMeta {
  suppliers: string[];
  handlers: string[];
  warehouses: string[];
  product_options: PurchaseReturnProductOption[];
}

export interface PurchaseReturnStats {
  today_return_count: number;
  month_return_quantity: number;
  draft_count: number;
  month_return_amount: string;
}

export interface PurchaseReturnFilters {
  status: string;
  supplier_name: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}
