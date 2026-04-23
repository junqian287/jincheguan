import { apiClient, withIdempotency } from "@/shared/lib/api/client";
import type {
  StockOutFrameOptions,
  StockOutFilters,
  StockOutMeta,
  StockOutOrderDetail,
  StockOutOrderListResponse,
  StockOutProductOption,
  StockOutStats,
  StockOutUpsertPayload,
  StockOutVehicleOption,
} from "@/features/sales/stock-out/types/stock-out";
import type { SalesBusinessType } from "@/features/sales/lib/business";

export type { StockOutUpsertPayload } from "@/features/sales/stock-out/types/stock-out";

const BASE = "/api/v1/stock-out-orders";

export async function fetchStockOutOrders(
  filters: Partial<StockOutFilters>
): Promise<StockOutOrderListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.outbound_type && filters.outbound_type !== "全部") {
    params.outbound_type = filters.outbound_type;
  }
  if (filters.customer_name && filters.customer_name !== "全部") {
    params.customer_name = filters.customer_name;
  }
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;

  const res = await apiClient.get<StockOutOrderListResponse>(BASE, { params });
  return res.data;
}

export async function fetchStockOutStats(businessType?: SalesBusinessType): Promise<StockOutStats> {
  const res = await apiClient.get<StockOutStats>(`${BASE}/stats`, {
    params: businessType ? { business_type: businessType } : undefined,
  });
  return res.data;
}

export async function fetchStockOutMeta(businessType?: SalesBusinessType): Promise<StockOutMeta> {
  const res = await apiClient.get<StockOutMeta>(`${BASE}/meta`, {
    params: businessType ? { business_type: businessType } : undefined,
  });
  return res.data;
}

export async function fetchStockOutVehicleOptions(
  search?: string,
  limit = 80
): Promise<StockOutVehicleOption[]> {
  const params: Record<string, string | number> = { limit };
  if (search?.trim()) params.search = search.trim();
  const res = await apiClient.get<StockOutVehicleOption[]>(`${BASE}/vehicle-options`, { params });
  return res.data;
}

export async function fetchStockOutProductOptions(
  vehicleId: string
): Promise<StockOutProductOption[]> {
  const res = await apiClient.get<StockOutProductOption[]>(`${BASE}/product-options`, {
    params: { vehicle_id: vehicleId },
  });
  return res.data;
}

export async function fetchStockOutFrameOptions(
  skuId: string
): Promise<StockOutFrameOptions> {
  const res = await apiClient.get<StockOutFrameOptions>(`${BASE}/frame-options`, {
    params: { sku_id: skuId },
  });
  return res.data;
}

export async function getStockOutOrder(id: string): Promise<StockOutOrderDetail> {
  const res = await apiClient.get<StockOutOrderDetail>(`${BASE}/${id}`);
  return res.data;
}

export async function createStockOutDraft(
  payload: StockOutUpsertPayload
): Promise<StockOutOrderDetail> {
  const res = await apiClient.post<StockOutOrderDetail>(BASE, payload);
  return res.data;
}

export async function updateStockOutDraft(
  id: string,
  payload: StockOutUpsertPayload
): Promise<StockOutOrderDetail> {
  const res = await apiClient.put<StockOutOrderDetail>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function confirmNewStockOutOrder(
  payload: StockOutUpsertPayload
): Promise<StockOutOrderDetail> {
  const res = await apiClient.post<StockOutOrderDetail>(
    `${BASE}/confirm`,
    payload,
    withIdempotency("stock-out-confirm-new")
  );
  return res.data;
}

export async function confirmExistingStockOutOrder(
  id: string,
  payload: StockOutUpsertPayload
): Promise<StockOutOrderDetail> {
  const res = await apiClient.post<StockOutOrderDetail>(
    `${BASE}/${id}/confirm`,
    payload,
    withIdempotency("stock-out-confirm-existing")
  );
  return res.data;
}

export async function deleteStockOutDraft(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function voidStockOutOrder(id: string): Promise<StockOutOrderDetail> {
  const res = await apiClient.post<StockOutOrderDetail>(`${BASE}/${id}/void`);
  return res.data;
}
