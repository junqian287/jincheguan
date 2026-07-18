"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchProfitLines, fetchProfitSummary } from "@/features/reporting/api/profit";
import type { ProfitFilters } from "@/features/reporting/types/profit";

export const PROFIT_SUMMARY_KEY = "profitSummary";
export const PROFIT_LINES_KEY = "profitLines";

export function useProfitSummary(filters: Partial<ProfitFilters>, enabled = true) {
  return useQuery({
    queryKey: [PROFIT_SUMMARY_KEY, filters],
    queryFn: () => fetchProfitSummary(filters),
    enabled,
    staleTime: 60_000,
  });
}

export function useProfitLines(filters: Partial<ProfitFilters>, enabled = true) {
  return useQuery({
    queryKey: [PROFIT_LINES_KEY, filters],
    queryFn: () => fetchProfitLines(filters),
    enabled,
    staleTime: 60_000,
  });
}
