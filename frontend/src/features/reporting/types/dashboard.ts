export type DashboardTone = "slate" | "blue" | "amber" | "red" | "green";

export interface DashboardHero {
  current_period_start: string;
  current_period_end: string;
  today_sales_amount: string;
  yesterday_sales_amount: string;
  today_sales_change_rate: number | null;
  today_income: string;
  today_expense: string;
  today_net: string;
  yesterday_net: string;
  month_income: string;
  month_expense: string;
  month_net: string;
  previous_month_net: string;
  net_change_amount: string;
  net_change_rate: number | null;
}

export interface DashboardKpis {
  total_stock: number;
  inventory_value: string;
  pending_documents: number;
  unsettled_amount: string;
  low_stock_models: number;
  out_of_stock_models: number;
  unsettled_record_count: number;
  missing_vehicle_profile_count: number;
}

export interface DashboardTodoItem {
  key: string;
  label: string;
  count: number;
  href: string;
  tone: DashboardTone;
}

export interface DashboardRiskItem {
  vehicle_id: string;
  vehicle_name: string;
  brand: string;
  current_stock: number;
  stock_warning: number;
  status_label: string;
  progress: number;
  href: string;
  tone: DashboardTone;
}

export interface DashboardRecentDocument {
  id: string;
  document_no: string;
  document_type: string;
  counterparty_name: string | null;
  amount: string;
  status: string;
  happened_at: string;
  href: string;
}

export interface DashboardTrendPoint {
  label: string;
  period_start: string;
  period_end: string;
  income: string;
  expense: string;
  net: string;
}

export interface DashboardSalesTrendPoint {
  label: string;
  period_start: string;
  period_end: string;
  sold_quantity: number;
}

export interface DashboardOverview {
  generated_at: string;
  hero: DashboardHero;
  kpis: DashboardKpis;
  todo_items: DashboardTodoItem[];
  risk_items: DashboardRiskItem[];
  recent_documents: DashboardRecentDocument[];
  monthly_trend: DashboardTrendPoint[];
  weekly_trend: DashboardTrendPoint[];
  sales_monthly_trend: DashboardSalesTrendPoint[];
  sales_weekly_trend: DashboardSalesTrendPoint[];
  sales_week_period_label: string;
}
