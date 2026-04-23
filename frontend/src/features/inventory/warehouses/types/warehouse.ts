export type WarehouseStatus = "启用" | "停用";

export interface Warehouse {
  id: string;
  name: string;
  contact_name: string | null;
  contact_phone: string | null;
  address: string | null;
  status: WarehouseStatus;
  is_default: boolean;
  remark: string | null;
  created_at: string;
  updated_at: string;
}

export interface WarehouseListResponse {
  total: number;
  items: Warehouse[];
}

export interface WarehousePayload {
  name: string;
  contact_name?: string;
  contact_phone?: string;
  address?: string;
  status: WarehouseStatus;
  is_default: boolean;
  remark?: string;
}
