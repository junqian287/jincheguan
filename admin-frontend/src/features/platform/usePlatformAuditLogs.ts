"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchPlatformAuditLogs } from "@/features/platform/auditApi";
import type { AuditLogFilters } from "@/features/platform/auditTypes";

export const PLATFORM_AUDIT_LOGS_KEY = "platformAuditLogs";

export function usePlatformAuditLogs(filters: Partial<AuditLogFilters>, enabled = true) {
  return useQuery({
    queryKey: [PLATFORM_AUDIT_LOGS_KEY, filters],
    queryFn: () => fetchPlatformAuditLogs(filters),
    enabled,
    staleTime: 15_000,
  });
}
