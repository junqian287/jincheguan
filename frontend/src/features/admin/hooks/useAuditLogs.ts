"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchAuditLogs } from "@/features/admin/api/audit-logs";
import type { AuditLogFilters } from "@/features/admin/types/audit-log";

export const AUDIT_LOGS_KEY = "auditLogs";

export function useAuditLogs(filters: Partial<AuditLogFilters>, enabled = true) {
  return useQuery({
    queryKey: [AUDIT_LOGS_KEY, filters],
    queryFn: () => fetchAuditLogs(filters),
    enabled,
    staleTime: 15_000,
  });
}
