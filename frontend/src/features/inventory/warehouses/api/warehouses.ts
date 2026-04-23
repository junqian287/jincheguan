import { apiClient } from "@/shared/lib/api/client";
import type {
  Warehouse,
  WarehouseListResponse,
  WarehousePayload,
} from "@/features/inventory/warehouses/types/warehouse";

const BASE = "/api/v1/warehouses";

export async function fetchWarehouses(search?: string): Promise<WarehouseListResponse> {
  const res = await apiClient.get<WarehouseListResponse>(BASE, {
    params: search?.trim() ? { search: search.trim() } : undefined,
  });
  return res.data;
}

export async function createWarehouse(payload: WarehousePayload): Promise<Warehouse> {
  const res = await apiClient.post<Warehouse>(BASE, payload);
  return res.data;
}

export async function updateWarehouse(id: string, payload: WarehousePayload): Promise<Warehouse> {
  const res = await apiClient.put<Warehouse>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function deleteWarehouse(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}
