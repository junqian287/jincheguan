export type ProfitEventType = "sale" | "return" | "exchange_return" | "exchange_sale";
export type ProfitCostStatus = "resolved" | "missing";

export interface ProfitFilters {
  start_date?: string;
  end_date?: string;
  business_type?: "全部" | "零售" | "批发";
  event_type?: "全部" | ProfitEventType;
  search?: string;
  skip?: number;
  limit?: number;
}

export interface ProfitSummary {
  period_start: string | null;
  period_end: string | null;
  net_sales_amount: string;
  cost_amount: string;
  gross_profit: string;
  gross_margin: string | null;
  sold_quantity: number;
  return_exchange_quantity: number;
  net_quantity: number;
  cost_missing_count: number;
}

export interface ProfitLine {
  id: string;
  event_type: ProfitEventType;
  event_at: string;
  business_type: string | null;
  source_order_type: string;
  source_order_id: string;
  source_order_no: string;
  related_stock_out_order_id: string | null;
  related_stock_out_order_no: string | null;
  frame_number: string;
  vehicle_id: string;
  sku_id: string;
  vehicle_name: string;
  brand: string;
  vehicle_category: string | null;
  vehicle_type: string | null;
  battery_spec: string | null;
  sku_color: string | null;
  customer_name: string | null;
  handler_name: string | null;
  quantity_change: number;
  sale_amount: string;
  cost_amount: string;
  gross_profit: string;
  gross_margin: string | null;
  cost_status: ProfitCostStatus;
  stock_in_order_id: string | null;
  stock_in_order_no: string | null;
  inbound_at: string | null;
}

export interface ProfitLineListResponse {
  total: number;
  items: ProfitLine[];
}
