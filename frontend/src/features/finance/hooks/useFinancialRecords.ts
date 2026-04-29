"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  fetchFinancialAging,
  createFinancialRecord,
  deleteFinancialRecord,
  fetchFinancialMeta,
  fetchFinancialRelatedOrderDetail,
  fetchFinancialRelatedOrderOptions,
  fetchFinancialRecords,
  fetchFinancialStats,
  fetchFinancialStatement,
  payFinancialRecord,
  updateFinancialRecord,
} from "@/features/finance/api/financial";
import type {
  FinancialFilters,
  FinancialPaymentPayload,
  FinancialRecordPayload,
  RelatedOrderType,
} from "@/features/finance/types/financial";

export const FINANCIAL_RECORDS_KEY = "financialRecords";
export const FINANCIAL_META_KEY = "financialMeta";
export const FINANCIAL_STATS_KEY = "financialStats";
export const FINANCIAL_RELATED_ORDER_OPTIONS_KEY = "financialRelatedOrderOptions";
export const FINANCIAL_RELATED_ORDER_DETAIL_KEY = "financialRelatedOrderDetail";
export const FINANCIAL_STATEMENT_KEY = "financialStatement";
export const FINANCIAL_AGING_KEY = "financialAging";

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

export function useFinancialRelatedOrderOptions(relatedOrderType: string, enabled = true) {
  return useQuery({
    queryKey: [FINANCIAL_RELATED_ORDER_OPTIONS_KEY, relatedOrderType],
    queryFn: () => fetchFinancialRelatedOrderOptions(relatedOrderType),
    enabled,
    staleTime: 30_000,
  });
}

export function useFinancialRelatedOrderDetail(
  params: { related_order_type: RelatedOrderType; related_order_id: string } | null
) {
  return useQuery({
    queryKey: [
      FINANCIAL_RELATED_ORDER_DETAIL_KEY,
      params?.related_order_type,
      params?.related_order_id,
    ],
    queryFn: () =>
      fetchFinancialRelatedOrderDetail(
        params?.related_order_type as RelatedOrderType,
        params?.related_order_id as string
      ),
    enabled: Boolean(params?.related_order_id) && params?.related_order_type !== "无",
    staleTime: 30_000,
  });
}

export function useFinancialStatement(
  params: { counterparty_name: string; start_date?: string; end_date?: string } | null,
  enabled = true
) {
  return useQuery({
    queryKey: [FINANCIAL_STATEMENT_KEY, params],
    queryFn: () => fetchFinancialStatement(params as { counterparty_name: string; start_date?: string; end_date?: string }),
    enabled: enabled && Boolean(params?.counterparty_name),
  });
}

export function useFinancialAging(
  params:
    | {
        entry_type?: "全部" | "收入" | "支出";
        counterparty_name?: string;
        as_of_date?: string;
      }
    | null,
  enabled = true
) {
  return useQuery({
    queryKey: [FINANCIAL_AGING_KEY, params],
    queryFn: () =>
      fetchFinancialAging(
        params as {
          entry_type?: "全部" | "收入" | "支出";
          counterparty_name?: string;
          as_of_date?: string;
        }
      ),
    enabled: enabled && Boolean(params),
  });
}

function useInvalidateFinancialQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [FINANCIAL_RECORDS_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_META_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_RELATED_ORDER_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_STATEMENT_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_AGING_KEY] });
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

export function usePayFinancialRecord() {
  const invalidate = useInvalidateFinancialQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: FinancialPaymentPayload }) =>
      payFinancialRecord(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("付款已登记");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
