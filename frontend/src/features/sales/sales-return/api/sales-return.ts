import { apiClient, withIdempotency } from "@/shared/lib/api/client";
import type {
  SalesReturnFilters,
  SalesReturnMeta,
  SalesReturnOrderDetail,
  SalesReturnOrderItemInput,
  SalesReturnOrderListResponse,
  SalesReturnSourceOrderOption,
  SalesReturnStats,
} from "@/features/sales/sales-return/types/sales-return";
import type { SalesBusinessType } from "@/features/sales/lib/business";

const BASE = "/api/v1/sales-return-orders";

export interface SalesReturnUpsertPayload {
  business_type?: SalesBusinessType;
  return_at?: string;
  source_order_type?: "stock_out" | "sales_exchange";
  source_order_id?: string;
  source_order_no?: string;
  source_stock_out_order_id?: string;
  source_stock_out_order_no?: string;
  customer_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: SalesReturnOrderItemInput[];
}

export async function fetchSalesReturnOrders(
  filters: Partial<SalesReturnFilters>,
  businessType?: SalesBusinessType
): Promise<SalesReturnOrderListResponse> {
  const params: Record<string, string | number> = {};
  if (businessType) params.business_type = businessType;
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.customer_name && filters.customer_name !== "全部") params.customer_name = filters.customer_name;
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;
  const res = await apiClient.get<SalesReturnOrderListResponse>(BASE, { params });
  return res.data;
}

export async function fetchSalesReturnStats(businessType?: SalesBusinessType): Promise<SalesReturnStats> {
  const res = await apiClient.get<SalesReturnStats>(`${BASE}/stats`, {
    params: businessType ? { business_type: businessType } : undefined,
  });
  return res.data;
}

export async function fetchSalesReturnMeta(businessType?: SalesBusinessType): Promise<SalesReturnMeta> {
  const res = await apiClient.get<SalesReturnMeta>(`${BASE}/meta`, {
    params: businessType ? { business_type: businessType } : undefined,
  });
  return res.data;
}

export async function fetchSalesReturnReturnableOrders(
  customerName: string,
  businessType?: SalesBusinessType
): Promise<SalesReturnSourceOrderOption[]> {
  const res = await apiClient.get<SalesReturnSourceOrderOption[]>(`${BASE}/returnable-orders`, {
    params: {
      customer_name: customerName.trim(),
      ...(businessType ? { business_type: businessType } : {}),
    },
  });
  return res.data;
}

export async function getSalesReturnOrder(id: string): Promise<SalesReturnOrderDetail> {
  const res = await apiClient.get<SalesReturnOrderDetail>(`${BASE}/${id}`);
  return res.data;
}

export async function createSalesReturnDraft(payload: SalesReturnUpsertPayload): Promise<SalesReturnOrderDetail> {
  const res = await apiClient.post<SalesReturnOrderDetail>(BASE, payload);
  return res.data;
}

export async function confirmNewSalesReturnOrder(payload: SalesReturnUpsertPayload): Promise<SalesReturnOrderDetail> {
  const res = await apiClient.post<SalesReturnOrderDetail>(
    `${BASE}/confirm`,
    payload,
    withIdempotency("sales-return-confirm-new")
  );
  return res.data;
}

export async function updateSalesReturnDraft(id: string, payload: SalesReturnUpsertPayload): Promise<SalesReturnOrderDetail> {
  const res = await apiClient.put<SalesReturnOrderDetail>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function confirmExistingSalesReturnOrder(id: string, payload: SalesReturnUpsertPayload): Promise<SalesReturnOrderDetail> {
  const res = await apiClient.post<SalesReturnOrderDetail>(
    `${BASE}/${id}/confirm`,
    payload,
    withIdempotency("sales-return-confirm-existing")
  );
  return res.data;
}

export async function deleteSalesReturnDraft(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function voidSalesReturnOrder(id: string): Promise<SalesReturnOrderDetail> {
  const res = await apiClient.post<SalesReturnOrderDetail>(`${BASE}/${id}/void`);
  return res.data;
}
