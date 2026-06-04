"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchProfitLines, fetchProfitSummary } from "@/features/reporting/api/profit";
import type { ProfitFilters } from "@/features/reporting/types/profit";

export const PROFIT_SUMMARY_KEY = "profitSummary";
export const PROFIT_LINES_KEY = "profitLines";

export function useProfitSummary(filters: Partial<ProfitFilters>) {
  return useQuery({
    queryKey: [PROFIT_SUMMARY_KEY, filters],
    queryFn: () => fetchProfitSummary(filters),
    staleTime: 15_000,
  });
}

export function useProfitLines(filters: Partial<ProfitFilters>) {
  return useQuery({
    queryKey: [PROFIT_LINES_KEY, filters],
    queryFn: () => fetchProfitLines(filters),
    staleTime: 15_000,
  });
}
