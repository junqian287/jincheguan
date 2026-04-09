export type CounterpartyRole = "客户" | "供应商" | "经销商";
export type CounterpartyStatus = "启用" | "停用";
export type CounterpartySubjectType = "个人" | "企业";

export interface Counterparty {
  id: string;
  subject_type: CounterpartySubjectType;
  name: string;
  roles: CounterpartyRole[];
  contact_name: string | null;
  phone: string | null;
  address: string | null;
  remark: string | null;
  status: CounterpartyStatus;
  created_at: string;
  updated_at: string;
}

export interface CounterpartyListResponse {
  total: number;
  items: Counterparty[];
}

export interface CounterpartyFilters {
  role: string;
  status: string;
  search: string;
  skip?: number;
  limit?: number;
}

export interface CounterpartyPayload {
  subject_type: CounterpartySubjectType;
  name: string;
  roles: CounterpartyRole[];
  contact_name?: string;
  phone?: string;
  address?: string;
  remark?: string;
  status: CounterpartyStatus;
}
