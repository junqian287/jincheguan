import { apiClient, withIdempotency } from "@/shared/lib/api/client";
import type {
  SalesExchangeFrameOptions,
  SalesExchangeFilters,
  SalesExchangeMeta,
  SalesExchangeOrderDetail,
  SalesExchangeOrderItemInput,
  SalesExchangeOrderListResponse,
  SalesExchangeProductOption,
  SalesExchangeStats,
  SalesExchangeVehicleOption,
} from "@/features/sales/sales-exchange/types/sales-exchange";
import type { SalesBusinessType } from "@/features/sales/lib/business";

const BASE = "/api/v1/sales-exchange-orders";

export interface SalesExchangeUpsertPayload {
  business_type?: SalesBusinessType;
  exchange_at?: string;
  source_stock_out_order_id?: string;
  source_stock_out_order_no?: string;
  customer_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: SalesExchangeOrderItemInput[];
}

export async function fetchSalesExchangeOrders(
  filters: Partial<SalesExchangeFilters>,
  businessType?: SalesBusinessType
): Promise<SalesExchangeOrderListResponse> {
  const params: Record<string, string | number> = {};
  if (businessType) params.business_type = businessType;
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.customer_name && filters.customer_name !== "全部") params.customer_name = filters.customer_name;
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;
  const res = await apiClient.get<SalesExchangeOrderListResponse>(BASE, { params });
  return res.data;
}

export async function fetchSalesExchangeStats(businessType?: SalesBusinessType): Promise<SalesExchangeStats> {
  const res = await apiClient.get<SalesExchangeStats>(`${BASE}/stats`, {
    params: businessType ? { business_type: businessType } : undefined,
  });
  return res.data;
}

export async function fetchSalesExchangeMeta(businessType?: SalesBusinessType): Promise<SalesExchangeMeta> {
  const res = await apiClient.get<SalesExchangeMeta>(`${BASE}/meta`, {
    params: businessType ? { business_type: businessType } : undefined,
  });
  return res.data;
}

export async function fetchSalesExchangeTargetVehicleOptions(
  search?: string,
  limit = 200
): Promise<SalesExchangeVehicleOption[]> {
  const params: Record<string, string | number> = { limit };
  if (search?.trim()) params.search = search.trim();
  const res = await apiClient.get<SalesExchangeVehicleOption[]>(`${BASE}/target-vehicle-options`, {
    params,
  });
  return res.data;
}

export async function fetchSalesExchangeTargetProductOptions(
  vehicleId: string
): Promise<SalesExchangeProductOption[]> {
  const res = await apiClient.get<SalesExchangeProductOption[]>(`${BASE}/target-product-options`, {
    params: { vehicle_id: vehicleId },
  });
  return res.data;
}

export async function fetchSalesExchangeTargetFrameOptions(
  skuId: string
): Promise<SalesExchangeFrameOptions> {
  const res = await apiClient.get<SalesExchangeFrameOptions>(`${BASE}/target-frame-options`, {
    params: { sku_id: skuId },
  });
  return res.data;
}

export async function getSalesExchangeOrder(id: string): Promise<SalesExchangeOrderDetail> {
  const res = await apiClient.get<SalesExchangeOrderDetail>(`${BASE}/${id}`);
  return res.data;
}

export async function createSalesExchangeDraft(payload: SalesExchangeUpsertPayload): Promise<SalesExchangeOrderDetail> {
  const res = await apiClient.post<SalesExchangeOrderDetail>(BASE, payload);
  return res.data;
}

export async function confirmNewSalesExchangeOrder(payload: SalesExchangeUpsertPayload): Promise<SalesExchangeOrderDetail> {
  const res = await apiClient.post<SalesExchangeOrderDetail>(
    `${BASE}/confirm`,
    payload,
    withIdempotency("sales-exchange-confirm-new")
  );
  return res.data;
}

export async function updateSalesExchangeDraft(id: string, payload: SalesExchangeUpsertPayload): Promise<SalesExchangeOrderDetail> {
  const res = await apiClient.put<SalesExchangeOrderDetail>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function confirmExistingSalesExchangeOrder(id: string, payload: SalesExchangeUpsertPayload): Promise<SalesExchangeOrderDetail> {
  const res = await apiClient.post<SalesExchangeOrderDetail>(
    `${BASE}/${id}/confirm`,
    payload,
    withIdempotency("sales-exchange-confirm-existing")
  );
  return res.data;
}

export async function deleteSalesExchangeDraft(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function voidSalesExchangeOrder(id: string): Promise<SalesExchangeOrderDetail> {
  const res = await apiClient.post<SalesExchangeOrderDetail>(`${BASE}/${id}/void`);
  return res.data;
}
