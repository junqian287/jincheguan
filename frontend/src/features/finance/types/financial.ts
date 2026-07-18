import type { CounterpartyRole } from "@/features/partners/types/counterparty";

export type FinancialEntryType = "收入" | "支出";
export type FinancialRecordStatus = "已结清" | "未结清";
export type FinancialReversalStatus = "正常" | "已冲销" | "冲销记录";
export type RelatedOrderType =
  | "无"
  | "入库单"
  | "出库单"
  | "采购下单"
  | "采购退货"
  | "采购换货"
  | "销售退货"
  | "销售换货";
export type LinkedRelatedOrderType = Exclude<RelatedOrderType, "无">;
export type FinancialAgingEntryType = "全部" | "收入" | "支出";

export interface FinancialCounterpartyOption {
  id: string;
  name: string;
  roles: CounterpartyRole[];
}

export interface FinancialAccountOption {
  id: string;
  name: string;
  account_type: string;
  balance: string;
}

export interface FinancialRelatedOrderOption {
  id: string;
  related_order_type: RelatedOrderType;
  order_no: string;
  counterparty_name: string | null;
  amount: string;
  occurred_at: string;
}

export interface FinancialRelatedOrderDetailItem {
  id: string;
  vehicle_name: string;
  brand: string;
  vehicle_category: string;
  vehicle_type: string | null;
  battery_spec: string | null;
  sku_color: string | null;
  quantity: number;
  unit_amount: string | null;
  unit_amount_label: string;
  line_total: string | null;
  frame_numbers: string[];
  remark: string | null;
}

export interface FinancialRelatedOrderDetail {
  id: string;
  related_order_type: LinkedRelatedOrderType;
  order_no: string;
  status: string;
  occurred_at: string;
  counterparty_label: string;
  counterparty_name: string | null;
  handler_name: string | null;
  warehouse_name: string | null;
  account_name: string | null;
  outbound_type: string | null;
  total_vehicle_types: number;
  total_quantity: number;
  total_amount: string | null;
  remark: string | null;
  attachment_count: number;
  items: FinancialRelatedOrderDetailItem[];
}

export interface FinancialAttachment {
  object_key: string;
  access_url: string;
  file_name: string;
  content_type: string | null;
  file_size: number | null;
}

export interface FinancialRecord {
  id: string;
  record_no: string;
  entry_type: FinancialEntryType;
  category: string;
  amount: string;
  reference_amount: string | null;
  occurred_at: string;
  account_id: string | null;
  account_name: string | null;
  counterparty_id: string | null;
  counterparty_name: string | null;
  handler_name: string | null;
  payment_method: string | null;
  status: FinancialRecordStatus;
  related_order_type: RelatedOrderType;
  related_order_id: string | null;
  related_order_no: string | null;
  reversal_status: FinancialReversalStatus;
  reversal_of_record_id: string | null;
  reversed_by_record_id: string | null;
  reversed_at: string | null;
  unsettled_amount: string;
  remark: string | null;
  attachments: FinancialAttachment[];
  created_at: string;
  updated_at: string;
}

export interface FinancialRecordListResponse {
  total: number;
  items: FinancialRecord[];
}

export interface FinancialMeta {
  accounts: FinancialAccountOption[];
  counterparties: FinancialCounterpartyOption[];
  handlers: string[];
  income_categories: string[];
  expense_categories: string[];
  payment_methods: string[];
  statuses: FinancialRecordStatus[];
  related_order_options: FinancialRelatedOrderOption[];
}

export interface FinancialStats {
  month_income: string;
  month_expense: string;
  month_net: string;
  unsettled_amount: string;
}

export interface FinancialStatementItem {
  id: string;
  record_no: string;
  occurred_at: string;
  entry_type: FinancialEntryType;
  category: string;
  amount: string;
  unsettled_amount: string;
  status: FinancialRecordStatus;
  account_name: string | null;
  payment_method: string | null;
  related_order_type: RelatedOrderType;
  related_order_no: string | null;
  reversal_status: FinancialReversalStatus;
  reversal_of_record_id: string | null;
  reversed_by_record_id: string | null;
  reversed_at: string | null;
  remark: string | null;
  attachment_count: number;
}

export interface FinancialStatementSummary {
  opening_balance: string;
  period_income: string;
  period_expense: string;
  period_net: string;
  unsettled_income: string;
  unsettled_expense: string;
  unsettled_balance: string;
  closing_balance: string;
  record_count: number;
}

export interface FinancialStatement {
  company_name: string;
  counterparty_name: string;
  start_date: string | null;
  end_date: string | null;
  generated_at: string;
  summary: FinancialStatementSummary;
  items: FinancialStatementItem[];
}

export interface FinancialAgingBucket {
  key: string;
  label: string;
  total_amount: string;
}

export interface FinancialAgingCounterpartyItem {
  counterparty_name: string;
  entry_type: FinancialEntryType;
  current_amount: string;
  days_31_60_amount: string;
  days_61_90_amount: string;
  days_91_plus_amount: string;
  total_amount: string;
  record_count: number;
  oldest_days: number;
  latest_occurred_at: string | null;
}

export interface FinancialAgingSummary {
  total_amount: string;
  total_counterparties: number;
  total_records: number;
  max_aging_days: number;
}

export interface FinancialAging {
  company_name: string;
  entry_type: FinancialAgingEntryType;
  counterparty_name: string | null;
  as_of_date: string;
  generated_at: string;
  summary: FinancialAgingSummary;
  buckets: FinancialAgingBucket[];
  items: FinancialAgingCounterpartyItem[];
}

export interface FinancialFilters {
  entry_type: string;
  category: string;
  status: string;
  counterparty_name: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}

export interface FinancialRecordPayload {
  entry_type: FinancialEntryType;
  category: string;
  amount: number;
  occurred_at?: string;
  account_id?: string;
  account_name?: string;
  counterparty_id?: string;
  counterparty_name?: string;
  handler_name?: string;
  payment_method?: string;
  status: FinancialRecordStatus;
  related_order_type: RelatedOrderType;
  related_order_id?: string;
  remark?: string;
  attachments?: FinancialAttachment[];
}

export interface FinancialPaymentPayload {
  amount: number;
  payment_method: string;
  account_id?: string;
  attachments?: FinancialAttachment[];
}
