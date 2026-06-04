import { apiClient } from "@/shared/lib/api/client";
import type { ProfitFilters, ProfitLineListResponse, ProfitSummary } from "@/features/reporting/types/profit";

const BASE = "/api/v1/profit";

function buildParams(filters: Partial<ProfitFilters>): Record<string, string | number> {
  const params: Record<string, string | number> = {};
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (filters.business_type && filters.business_type !== "全部") params.business_type = filters.business_type;
  if (filters.event_type && filters.event_type !== "全部") params.event_type = filters.event_type;
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;
  return params;
}

export async function fetchProfitSummary(filters: Partial<ProfitFilters>): Promise<ProfitSummary> {
  const res = await apiClient.get<ProfitSummary>(`${BASE}/summary`, { params: buildParams(filters) });
  return res.data;
}

export async function fetchProfitLines(filters: Partial<ProfitFilters>): Promise<ProfitLineListResponse> {
  const res = await apiClient.get<ProfitLineListResponse>(`${BASE}/lines`, { params: buildParams(filters) });
  return res.data;
}
