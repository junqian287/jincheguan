import { apiClient } from "@/shared/lib/api/client";
import type { AuditLogFilters, AuditLogListResponse } from "@/features/platform/auditTypes";

const BASE = "/api/v1/platform/audit-logs";

export async function fetchPlatformAuditLogs(
  filters: Partial<AuditLogFilters>
): Promise<AuditLogListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.action && filters.action !== "全部") params.action = filters.action;
  if (filters.resource_type && filters.resource_type !== "全部") {
    params.resource_type = filters.resource_type;
  }
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;

  const res = await apiClient.get<AuditLogListResponse>(BASE, { params });
  return res.data;
}
