import type { CounterpartyRole } from "./counterparty";

export type FinancialEntryType = "收入" | "支出";
export type FinancialRecordStatus = "已结清" | "未结清";
export type RelatedOrderType = "无" | "入库单" | "出库单";

export interface FinancialCounterpartyOption {
  id: string;
  name: string;
  roles: CounterpartyRole[];
}

export interface FinancialRelatedOrderOption {
  id: string;
  related_order_type: RelatedOrderType;
  order_no: string;
  counterparty_name: string | null;
  amount: string;
  occurred_at: string;
}

export interface FinancialRecord {
  id: string;
  record_no: string;
  entry_type: FinancialEntryType;
  category: string;
  amount: string;
  occurred_at: string;
  counterparty_id: string | null;
  counterparty_name: string | null;
  handler_name: string | null;
  payment_method: string | null;
  status: FinancialRecordStatus;
  related_order_type: RelatedOrderType;
  related_order_id: string | null;
  related_order_no: string | null;
  remark: string | null;
  created_at: string;
  updated_at: string;
}

export interface FinancialRecordListResponse {
  total: number;
  items: FinancialRecord[];
}

export interface FinancialMeta {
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
  counterparty_id?: string;
  counterparty_name?: string;
  handler_name?: string;
  payment_method?: string;
  status: FinancialRecordStatus;
  related_order_type: RelatedOrderType;
  related_order_id?: string;
  remark?: string;
}
