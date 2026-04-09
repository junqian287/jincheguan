import { apiClient } from "./client";
import type {
  FinancialFilters,
  FinancialMeta,
  FinancialRecord,
  FinancialRecordListResponse,
  FinancialRecordPayload,
  FinancialStats,
} from "@/types/financial";

const BASE = "/api/v1/financial-records";

export async function fetchFinancialRecords(
  filters: Partial<FinancialFilters>
): Promise<FinancialRecordListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.entry_type && filters.entry_type !== "全部") params.entry_type = filters.entry_type;
  if (filters.category && filters.category !== "全部") params.category = filters.category;
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.counterparty_name && filters.counterparty_name !== "全部") {
    params.counterparty_name = filters.counterparty_name;
  }
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;
  const res = await apiClient.get<FinancialRecordListResponse>(BASE, { params });
  return res.data;
}

export async function fetchFinancialStats(): Promise<FinancialStats> {
  const res = await apiClient.get<FinancialStats>(`${BASE}/stats`);
  return res.data;
}

export async function fetchFinancialMeta(): Promise<FinancialMeta> {
  const res = await apiClient.get<FinancialMeta>(`${BASE}/meta`);
  return res.data;
}

export async function createFinancialRecord(payload: FinancialRecordPayload): Promise<FinancialRecord> {
  const res = await apiClient.post<FinancialRecord>(BASE, payload);
  return res.data;
}

export async function updateFinancialRecord(
  id: string,
  payload: FinancialRecordPayload
): Promise<FinancialRecord> {
  const res = await apiClient.put<FinancialRecord>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function deleteFinancialRecord(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}
