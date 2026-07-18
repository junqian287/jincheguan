"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchDashboardOverview } from "@/features/reporting/api/dashboard";

export const DASHBOARD_OVERVIEW_KEY = "dashboardOverview";

export function useDashboardOverview(enabled = true) {
  return useQuery({
    queryKey: [DASHBOARD_OVERVIEW_KEY],
    queryFn: fetchDashboardOverview,
    enabled,
    staleTime: 15_000,
  });
}
