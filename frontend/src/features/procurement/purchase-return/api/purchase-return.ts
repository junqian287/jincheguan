import { apiClient, withIdempotency } from "@/shared/lib/api/client";
import type {
  PurchaseReturnFilters,
  PurchaseReturnMeta,
  PurchaseReturnOrderDetail,
  PurchaseReturnOrderItemInput,
  PurchaseReturnOrderListResponse,
  PurchaseReturnProductOption,
  PurchaseReturnSourceDetail,
  PurchaseReturnSourceStockInOrder,
  PurchaseReturnStats,
  PurchaseReturnVehicleOption,
} from "@/features/procurement/purchase-return/types/purchase-return";

const BASE = "/api/v1/purchase-return-orders";

export interface PurchaseReturnUpsertPayload {
  return_at?: string;
  supplier_name?: string;
  source_stock_in_order_id?: string;
  source_stock_in_order_no?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: PurchaseReturnOrderItemInput[];
}

export async function fetchPurchaseReturnOrders(
  filters: Partial<PurchaseReturnFilters>
): Promise<PurchaseReturnOrderListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.supplier_name && filters.supplier_name !== "全部") params.supplier_name = filters.supplier_name;
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;

  const res = await apiClient.get<PurchaseReturnOrderListResponse>(BASE, { params });
  return res.data;
}

export async function fetchPurchaseReturnStats(): Promise<PurchaseReturnStats> {
  const res = await apiClient.get<PurchaseReturnStats>(`${BASE}/stats`);
  return res.data;
}

export async function fetchPurchaseReturnMeta(): Promise<PurchaseReturnMeta> {
  const res = await apiClient.get<PurchaseReturnMeta>(`${BASE}/meta`);
  return res.data;
}

export async function fetchPurchaseReturnVehicleOptions(
  search?: string,
  limit = 300
): Promise<PurchaseReturnVehicleOption[]> {
  const params: Record<string, string | number> = { limit };
  if (search?.trim()) params.search = search.trim();
  const res = await apiClient.get<PurchaseReturnVehicleOption[]>(`${BASE}/vehicle-options`, { params });
  return res.data;
}

export async function fetchPurchaseReturnProductOptions(
  vehicleId: string
): Promise<PurchaseReturnProductOption[]> {
  const res = await apiClient.get<PurchaseReturnProductOption[]>(`${BASE}/product-options`, {
    params: { vehicle_id: vehicleId },
  });
  return res.data;
}

export async function fetchPurchaseReturnSourceStockInOrders(filters?: {
  supplier_name?: string;
  search?: string;
  limit?: number;
}): Promise<PurchaseReturnSourceStockInOrder[]> {
  const params: Record<string, string | number> = {};
  if (filters?.supplier_name?.trim()) params.supplier_name = filters.supplier_name.trim();
  if (filters?.search?.trim()) params.search = filters.search.trim();
  if (typeof filters?.limit === "number") params.limit = filters.limit;
  const res = await apiClient.get<PurchaseReturnSourceStockInOrder[]>(`${BASE}/source-stock-in-orders`, {
    params,
  });
  return res.data;
}

export async function fetchPurchaseReturnSourceStockInDetail(
  sourceOrderId: string
): Promise<PurchaseReturnSourceDetail> {
  const res = await apiClient.get<PurchaseReturnSourceDetail>(`${BASE}/source-stock-in-orders/${sourceOrderId}`);
  return res.data;
}

export async function getPurchaseReturnOrder(id: string): Promise<PurchaseReturnOrderDetail> {
  const res = await apiClient.get<PurchaseReturnOrderDetail>(`${BASE}/${id}`);
  return res.data;
}

export async function createPurchaseReturnDraft(
  payload: PurchaseReturnUpsertPayload
): Promise<PurchaseReturnOrderDetail> {
  const res = await apiClient.post<PurchaseReturnOrderDetail>(BASE, payload);
  return res.data;
}

export async function confirmNewPurchaseReturnOrder(
  payload: PurchaseReturnUpsertPayload
): Promise<PurchaseReturnOrderDetail> {
  const res = await apiClient.post<PurchaseReturnOrderDetail>(
    `${BASE}/confirm`,
    payload,
    withIdempotency("purchase-return-confirm-new")
  );
  return res.data;
}

export async function updatePurchaseReturnDraft(
  id: string,
  payload: PurchaseReturnUpsertPayload
): Promise<PurchaseReturnOrderDetail> {
  const res = await apiClient.put<PurchaseReturnOrderDetail>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function confirmExistingPurchaseReturnOrder(
  id: string,
  payload: PurchaseReturnUpsertPayload
): Promise<PurchaseReturnOrderDetail> {
  const res = await apiClient.post<PurchaseReturnOrderDetail>(
    `${BASE}/${id}/confirm`,
    payload,
    withIdempotency("purchase-return-confirm-existing")
  );
  return res.data;
}

export async function deletePurchaseReturnDraft(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function voidPurchaseReturnOrder(id: string): Promise<PurchaseReturnOrderDetail> {
  const res = await apiClient.post<PurchaseReturnOrderDetail>(`${BASE}/${id}/void`);
  return res.data;
}
