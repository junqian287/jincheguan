import { apiClient, withIdempotency } from "@/shared/lib/api/client";
import type {
  PurchaseExchangeFilters,
  PurchaseExchangeMeta,
  PurchaseExchangeOrderDetail,
  PurchaseExchangeOrderItemInput,
  PurchaseExchangeOrderListResponse,
  PurchaseExchangeProductOption,
  PurchaseExchangeSourceDetail,
  PurchaseExchangeSourceStockInOrder,
  PurchaseExchangeStats,
  PurchaseExchangeVehicleOption,
} from "@/features/procurement/purchase-exchange/types/purchase-exchange";

const BASE = "/api/v1/purchase-exchange-orders";

export interface PurchaseExchangeUpsertPayload {
  exchange_at?: string;
  supplier_name?: string;
  source_stock_in_order_id?: string;
  source_stock_in_order_no?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: PurchaseExchangeOrderItemInput[];
}

export async function fetchPurchaseExchangeOrders(
  filters: Partial<PurchaseExchangeFilters>
): Promise<PurchaseExchangeOrderListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.supplier_name && filters.supplier_name !== "全部") params.supplier_name = filters.supplier_name;
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;
  const res = await apiClient.get<PurchaseExchangeOrderListResponse>(BASE, { params });
  return res.data;
}

export async function fetchPurchaseExchangeStats(): Promise<PurchaseExchangeStats> {
  const res = await apiClient.get<PurchaseExchangeStats>(`${BASE}/stats`);
  return res.data;
}

export async function fetchPurchaseExchangeMeta(): Promise<PurchaseExchangeMeta> {
  const res = await apiClient.get<PurchaseExchangeMeta>(`${BASE}/meta`);
  return res.data;
}

export async function fetchPurchaseExchangeVehicleOptions(
  search?: string,
  limit = 300
): Promise<PurchaseExchangeVehicleOption[]> {
  const params: Record<string, string | number> = { limit };
  if (search?.trim()) params.search = search.trim();
  const res = await apiClient.get<PurchaseExchangeVehicleOption[]>(`${BASE}/vehicle-options`, { params });
  return res.data;
}

export async function fetchPurchaseExchangeProductOptions(
  vehicleId: string
): Promise<PurchaseExchangeProductOption[]> {
  const res = await apiClient.get<PurchaseExchangeProductOption[]>(`${BASE}/product-options`, {
    params: { vehicle_id: vehicleId },
  });
  return res.data;
}

export async function fetchPurchaseExchangeSourceStockInOrders(filters?: {
  supplier_name?: string;
  search?: string;
  limit?: number;
}): Promise<PurchaseExchangeSourceStockInOrder[]> {
  const params: Record<string, string | number> = {};
  if (filters?.supplier_name?.trim()) params.supplier_name = filters.supplier_name.trim();
  if (filters?.search?.trim()) params.search = filters.search.trim();
  if (typeof filters?.limit === "number") params.limit = filters.limit;
  const res = await apiClient.get<PurchaseExchangeSourceStockInOrder[]>(`${BASE}/source-stock-in-orders`, {
    params,
  });
  return res.data;
}

export async function fetchPurchaseExchangeSourceStockInDetail(
  sourceOrderId: string
): Promise<PurchaseExchangeSourceDetail> {
  const res = await apiClient.get<PurchaseExchangeSourceDetail>(`${BASE}/source-stock-in-orders/${sourceOrderId}`);
  return res.data;
}

export async function getPurchaseExchangeOrder(id: string): Promise<PurchaseExchangeOrderDetail> {
  const res = await apiClient.get<PurchaseExchangeOrderDetail>(`${BASE}/${id}`);
  return res.data;
}

export async function createPurchaseExchangeDraft(
  payload: PurchaseExchangeUpsertPayload
): Promise<PurchaseExchangeOrderDetail> {
  const res = await apiClient.post<PurchaseExchangeOrderDetail>(BASE, payload);
  return res.data;
}

export async function updatePurchaseExchangeDraft(
  id: string,
  payload: PurchaseExchangeUpsertPayload
): Promise<PurchaseExchangeOrderDetail> {
  const res = await apiClient.put<PurchaseExchangeOrderDetail>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function confirmNewPurchaseExchangeOrder(
  payload: PurchaseExchangeUpsertPayload
): Promise<PurchaseExchangeOrderDetail> {
  const res = await apiClient.post<PurchaseExchangeOrderDetail>(
    `${BASE}/confirm`,
    payload,
    withIdempotency("purchase-exchange-confirm-new")
  );
  return res.data;
}

export async function confirmExistingPurchaseExchangeOrder(
  id: string,
  payload: PurchaseExchangeUpsertPayload
): Promise<PurchaseExchangeOrderDetail> {
  const res = await apiClient.post<PurchaseExchangeOrderDetail>(
    `${BASE}/${id}/confirm`,
    payload,
    withIdempotency("purchase-exchange-confirm-existing")
  );
  return res.data;
}

export async function deletePurchaseExchangeDraft(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function voidPurchaseExchangeOrder(id: string): Promise<PurchaseExchangeOrderDetail> {
  const res = await apiClient.post<PurchaseExchangeOrderDetail>(`${BASE}/${id}/void`);
  return res.data;
}
