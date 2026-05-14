export type CounterpartyRole = "客户" | "供应商" | "经销商" | "检测人" | "检测场";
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
  id_card_number: string | null;
  id_card_front_key: string | null;
  id_card_front_url: string | null;
  id_card_back_key: string | null;
  id_card_back_url: string | null;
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
  id_card_number?: string;
  id_card_front_key?: string;
  id_card_front_url?: string;
  id_card_back_key?: string;
  id_card_back_url?: string;
  remark?: string;
  status: CounterpartyStatus;
}
