import { apiClient } from "./client";
import type {
  SalesExchangeFilters,
  SalesExchangeMeta,
  SalesExchangeOrderDetail,
  SalesExchangeOrderItemInput,
  SalesExchangeOrderListResponse,
  SalesExchangeStats,
} from "@/types/sales-exchange";

const BASE = "/api/v1/sales-exchange-orders";

export interface SalesExchangeUpsertPayload {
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
  filters: Partial<SalesExchangeFilters>
): Promise<SalesExchangeOrderListResponse> {
  const params: Record<string, string | number> = {};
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

export async function fetchSalesExchangeStats(): Promise<SalesExchangeStats> {
  const res = await apiClient.get<SalesExchangeStats>(`${BASE}/stats`);
  return res.data;
}

export async function fetchSalesExchangeMeta(customer_name?: string): Promise<SalesExchangeMeta> {
  const params: Record<string, string> = {};
  if (customer_name?.trim()) params.customer_name = customer_name.trim();
  const res = await apiClient.get<SalesExchangeMeta>(`${BASE}/meta`, { params });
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
  const res = await apiClient.post<SalesExchangeOrderDetail>(`${BASE}/confirm`, payload);
  return res.data;
}

export async function updateSalesExchangeDraft(id: string, payload: SalesExchangeUpsertPayload): Promise<SalesExchangeOrderDetail> {
  const res = await apiClient.put<SalesExchangeOrderDetail>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function confirmExistingSalesExchangeOrder(id: string, payload: SalesExchangeUpsertPayload): Promise<SalesExchangeOrderDetail> {
  const res = await apiClient.post<SalesExchangeOrderDetail>(`${BASE}/${id}/confirm`, payload);
  return res.data;
}

export async function deleteSalesExchangeDraft(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}
