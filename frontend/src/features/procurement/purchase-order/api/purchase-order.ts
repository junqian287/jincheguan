import { apiClient, withIdempotency } from "@/shared/lib/api/client";
import type {
  PurchaseOrderDetail,
  PurchaseOrderFilters,
  PurchaseOrderItemInput,
  PurchaseOrderListResponse,
  PurchaseOrderMeta,
  PurchaseOrderProductOption,
  PurchaseOrderStats,
  PurchaseOrderVehicleOption,
} from "@/features/procurement/purchase-order/types/purchase-order";

const BASE = "/api/v1/purchase-orders";
const PURCHASE_ORDER_MUTATION_TIMEOUT = 60_000;

export interface PurchaseOrderUpsertPayload {
  ordered_at?: string;
  supplier_name?: string;
  handler_name?: string;
  remark?: string;
  total_amount?: number;
  items: PurchaseOrderItemInput[];
}

export async function fetchPurchaseOrders(
  filters: Partial<PurchaseOrderFilters>
): Promise<PurchaseOrderListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.supplier_name && filters.supplier_name !== "全部") {
    params.supplier_name = filters.supplier_name;
  }
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;

  const res = await apiClient.get<PurchaseOrderListResponse>(BASE, { params });
  return res.data;
}

export async function fetchPurchaseOrderStats(): Promise<PurchaseOrderStats> {
  const res = await apiClient.get<PurchaseOrderStats>(`${BASE}/stats`);
  return res.data;
}

export async function fetchPurchaseOrderMeta(): Promise<PurchaseOrderMeta> {
  const res = await apiClient.get<PurchaseOrderMeta>(`${BASE}/meta`);
  return res.data;
}

export async function fetchPurchaseOrderVehicleOptions(
  search?: string,
  limit = 300
): Promise<PurchaseOrderVehicleOption[]> {
  const params: Record<string, string | number> = { limit };
  if (search?.trim()) params.search = search.trim();
  const res = await apiClient.get<PurchaseOrderVehicleOption[]>(`${BASE}/vehicle-options`, { params });
  return res.data;
}

export async function fetchPurchaseOrderProductOptions(
  vehicleId: string
): Promise<PurchaseOrderProductOption[]> {
  const res = await apiClient.get<PurchaseOrderProductOption[]>(`${BASE}/product-options`, {
    params: { vehicle_id: vehicleId },
  });
  return res.data;
}

export async function getPurchaseOrder(id: string): Promise<PurchaseOrderDetail> {
  const res = await apiClient.get<PurchaseOrderDetail>(`${BASE}/${id}`);
  return res.data;
}

export async function createPurchaseOrderDraft(
  payload: PurchaseOrderUpsertPayload
): Promise<PurchaseOrderDetail> {
  const res = await apiClient.post<PurchaseOrderDetail>(BASE, payload, {
    timeout: PURCHASE_ORDER_MUTATION_TIMEOUT,
  });
  return res.data;
}

export async function updatePurchaseOrderDraft(
  id: string,
  payload: PurchaseOrderUpsertPayload
): Promise<PurchaseOrderDetail> {
  const res = await apiClient.put<PurchaseOrderDetail>(`${BASE}/${id}`, payload, {
    timeout: PURCHASE_ORDER_MUTATION_TIMEOUT,
  });
  return res.data;
}

export async function confirmNewPurchaseOrder(
  payload: PurchaseOrderUpsertPayload
): Promise<PurchaseOrderDetail> {
  const res = await apiClient.post<PurchaseOrderDetail>(
    `${BASE}/confirm`,
    payload,
    withIdempotency("purchase-order-confirm-new", {
      timeout: PURCHASE_ORDER_MUTATION_TIMEOUT,
    })
  );
  return res.data;
}

export async function confirmExistingPurchaseOrder(
  id: string,
  payload: PurchaseOrderUpsertPayload
): Promise<PurchaseOrderDetail> {
  const res = await apiClient.post<PurchaseOrderDetail>(
    `${BASE}/${id}/confirm`,
    payload,
    withIdempotency("purchase-order-confirm-existing", {
      timeout: PURCHASE_ORDER_MUTATION_TIMEOUT,
    })
  );
  return res.data;
}

export async function deletePurchaseOrderDraft(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function voidPurchaseOrder(id: string): Promise<PurchaseOrderDetail> {
  const res = await apiClient.post<PurchaseOrderDetail>(`${BASE}/${id}/void`);
  return res.data;
}

export async function markPurchaseOrderInbound(id: string): Promise<PurchaseOrderDetail> {
  const res = await apiClient.post<PurchaseOrderDetail>(`${BASE}/${id}/inbound`, undefined, {
    timeout: PURCHASE_ORDER_MUTATION_TIMEOUT,
  });
  return res.data;
}
