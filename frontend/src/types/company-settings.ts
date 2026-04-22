export interface CompanySettings {
  default_stock_warning: number;
  finance_income_categories: string[];
  finance_expense_categories: string[];
  finance_payment_methods: string[];
  created_at: string;
  updated_at: string;
}

export interface CompanySettingsPayload {
  default_stock_warning: number;
  finance_income_categories: string[];
  finance_expense_categories: string[];
  finance_payment_methods: string[];
}
