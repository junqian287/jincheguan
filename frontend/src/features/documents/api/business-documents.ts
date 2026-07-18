import { apiClient } from "@/shared/lib/api/client";
import type { SalesBusinessType } from "@/features/sales/lib/business";

export type PurchaseDocumentKind = "purchase_order" | "stock_in" | "purchase_return" | "purchase_exchange";
export type SalesDocumentKind = "stock_out" | "sales_return" | "sales_exchange";
export type BusinessDocumentKind = PurchaseDocumentKind | SalesDocumentKind;

export interface BusinessDocumentFilters {
  kind?: string;
  status?: string;
  counterparty_name?: string;
  search?: string;
  start_date?: string;
  end_date?: string;
  skip?: number;
  limit?: number;
}

export interface BusinessDocumentRow {
  id: string;
  document_kind: BusinessDocumentKind;
  document_type_label: string;
  order_no: string;
  counterparty_name: string | null;
  total_items: number;
  total_quantity: number;
  amount: string | null;
  status: string;
  business_at: string;
  business_type?: SalesBusinessType | null;
  source_order_no?: string | null;
}

export interface BusinessDocumentListResponse {
  total: number;
  items: BusinessDocumentRow[];
}

function buildParams(filters: BusinessDocumentFilters) {
  const params: Record<string, string | number> = {};
  if (filters.kind && filters.kind !== "全部" && filters.kind !== "all") params.kind = filters.kind;
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.counterparty_name && filters.counterparty_name !== "全部") {
    params.counterparty_name = filters.counterparty_name;
  }
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;
  return params;
}

export async function fetchPurchaseDocuments(
  filters: BusinessDocumentFilters
): Promise<BusinessDocumentListResponse> {
  const res = await apiClient.get<BusinessDocumentListResponse>("/api/v1/purchase-documents", {
    params: buildParams(filters),
  });
  return res.data;
}

export async function fetchSalesDocuments(
  filters: BusinessDocumentFilters,
  businessType: SalesBusinessType
): Promise<BusinessDocumentListResponse> {
  const res = await apiClient.get<BusinessDocumentListResponse>("/api/v1/sales-documents", {
    params: { ...buildParams(filters), business_type: businessType },
  });
  return res.data;
}
