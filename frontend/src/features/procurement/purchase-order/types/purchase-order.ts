export type PurchaseOrderStatus = "草稿" | "已下单" | "已入库" | "已作废";
export type PurchaseOrderProductType = "整车" | "电池" | "配件";

export interface PurchaseOrderProductOption {
  sku_id: string;
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
  product_type: PurchaseOrderProductType;
  requires_frame_tracking: boolean;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  compatible_model: string | null;
  color: string | null;
  current_stock: number;
  default_unit_cost: string | null;
}

export interface PurchaseOrderVehicleOption {
  vehicle_id: string;
  label: string;
  brand: string;
  model_name: string;
  product_type: PurchaseOrderProductType;
  requires_frame_tracking: boolean;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  compatible_model: string | null;
  default_unit_cost: string | null;
}

export interface PurchaseOrderItemInput {
  sku_id: string;
  quantity: number;
  unit_cost?: number;
  line_total?: number;
  remark?: string;
}

export interface PurchaseOrderItem {
  id: string;
  vehicle_id: string;
  sku_id: string;
  vehicle_name: string;
  brand: string;
  product_type: PurchaseOrderProductType;
  requires_frame_tracking: boolean;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  sku_color: string | null;
  quantity: number;
  unit_cost: string;
  line_total: string;
  remark: string | null;
  sort_order: number;
  created_at: string;
}

export interface PurchaseOrderSummary {
  id: string;
  order_no: string;
  status: PurchaseOrderStatus;
  ordered_at: string;
  supplier_name: string | null;
  handler_name: string | null;
  remark: string | null;
  total_vehicle_types: number;
  total_quantity: number;
  total_amount: string;
  confirmed_at: string | null;
  inbound_at: string | null;
  voided_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PurchaseOrderDetail extends PurchaseOrderSummary {
  items: PurchaseOrderItem[];
}

export interface PurchaseOrderListResponse {
  total: number;
  items: PurchaseOrderSummary[];
}

export interface PurchaseOrderMeta {
  suppliers: string[];
  handlers: string[];
  product_options: PurchaseOrderProductOption[];
}

export interface PurchaseOrderStats {
  today_order_count: number;
  month_order_quantity: number;
  draft_count: number;
  month_order_amount: string;
}

export interface PurchaseOrderFilters {
  status: string;
  supplier_name: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}
