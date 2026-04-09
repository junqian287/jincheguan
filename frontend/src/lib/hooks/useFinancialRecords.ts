"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  createFinancialRecord,
  deleteFinancialRecord,
  fetchFinancialMeta,
  fetchFinancialRecords,
  fetchFinancialStats,
  updateFinancialRecord,
} from "@/lib/api/financial";
import type { FinancialFilters, FinancialRecordPayload } from "@/types/financial";

export const FINANCIAL_RECORDS_KEY = "financialRecords";
export const FINANCIAL_META_KEY = "financialMeta";
export const FINANCIAL_STATS_KEY = "financialStats";

export function useFinancialRecords(filters: Partial<FinancialFilters>) {
  return useQuery({
    queryKey: [FINANCIAL_RECORDS_KEY, filters],
    queryFn: () => fetchFinancialRecords(filters),
  });
}

export function useFinancialStats() {
  return useQuery({
    queryKey: [FINANCIAL_STATS_KEY],
    queryFn: fetchFinancialStats,
  });
}

export function useFinancialMeta() {
  return useQuery({
    queryKey: [FINANCIAL_META_KEY],
    queryFn: fetchFinancialMeta,
    staleTime: 60_000,
  });
}

function useInvalidateFinancialQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [FINANCIAL_RECORDS_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_META_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_STATS_KEY] });
  };
}

export function useCreateFinancialRecord() {
  const invalidate = useInvalidateFinancialQueries();
  return useMutation({
    mutationFn: (payload: FinancialRecordPayload) => createFinancialRecord(payload),
    onSuccess: () => {
      invalidate();
      toast.success("收支记录已新增");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateFinancialRecord() {
  const invalidate = useInvalidateFinancialQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: FinancialRecordPayload }) =>
      updateFinancialRecord(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("收支记录已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteFinancialRecord() {
  const invalidate = useInvalidateFinancialQueries();
  return useMutation({
    mutationFn: deleteFinancialRecord,
    onSuccess: () => {
      invalidate();
      toast.success("收支记录已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
