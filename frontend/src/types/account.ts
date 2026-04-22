export type AccountType = "银行卡" | "微信" | "支付宝" | "现金" | "其他";
export type AccountStatus = "启用" | "停用";
export type AccountTransactionEntryType = "收入" | "支出";

export interface Account {
  id: string;
  account_no: string;
  name: string;
  account_type: AccountType;
  institution_name: string | null;
  account_holder: string | null;
  balance: string;
  status: AccountStatus;
  remark: string | null;
  created_at: string;
  updated_at: string;
}

export interface AccountTransaction {
  id: string;
  account_id: string;
  transaction_no: string;
  entry_type: AccountTransactionEntryType;
  amount: string;
  balance_before: string;
  balance_after: string;
  occurred_at: string;
  source_type: string;
  source_id: string | null;
  source_no: string | null;
  counterparty_name: string | null;
  remark: string | null;
  created_at: string;
  updated_at: string;
}

export interface AccountListResponse {
  total: number;
  items: Account[];
}

export interface AccountTransactionListResponse {
  total: number;
  items: AccountTransaction[];
}

export interface AccountStats {
  total_balance: string;
  enabled_accounts: number;
  month_income: string;
  month_expense: string;
}

export interface AccountPayload {
  name: string;
  account_type: AccountType;
  institution_name?: string;
  account_holder?: string;
  initial_balance: number;
  status: AccountStatus;
  remark?: string;
}

export interface AccountAdjustPayload {
  entry_type: AccountTransactionEntryType;
  amount: number;
  occurred_at?: string;
  remark?: string;
}
