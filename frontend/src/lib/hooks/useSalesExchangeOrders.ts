"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  confirmExistingSalesExchangeOrder,
  confirmNewSalesExchangeOrder,
  createSalesExchangeDraft,
  deleteSalesExchangeDraft,
  fetchSalesExchangeMeta,
  fetchSalesExchangeOrders,
  fetchSalesExchangeStats,
  getSalesExchangeOrder,
  updateSalesExchangeDraft,
  type SalesExchangeUpsertPayload,
} from "@/lib/api/sales-exchange";
import type { SalesExchangeFilters } from "@/types/sales-exchange";

export const SALES_EXCHANGE_ORDERS_KEY = "salesExchangeOrders";
export const SALES_EXCHANGE_STATS_KEY = "salesExchangeStats";
export const SALES_EXCHANGE_META_KEY = "salesExchangeMeta";
export const SALES_EXCHANGE_DETAIL_KEY = "salesExchangeDetail";

export function useSalesExchangeOrders(filters: Partial<SalesExchangeFilters>) {
  return useQuery({
    queryKey: [SALES_EXCHANGE_ORDERS_KEY, filters],
    queryFn: () => fetchSalesExchangeOrders(filters),
  });
}

export function useSalesExchangeStats() {
  return useQuery({
    queryKey: [SALES_EXCHANGE_STATS_KEY],
    queryFn: fetchSalesExchangeStats,
    staleTime: 15_000,
  });
}

export function useSalesExchangeMeta(customerName?: string) {
  return useQuery({
    queryKey: [SALES_EXCHANGE_META_KEY, customerName ?? ""],
    queryFn: () => fetchSalesExchangeMeta(customerName),
    staleTime: 30_000,
  });
}

export function useSalesExchangeOrder(id: string | null) {
  return useQuery({
    queryKey: [SALES_EXCHANGE_DETAIL_KEY, id],
    queryFn: () => getSalesExchangeOrder(id as string),
    enabled: Boolean(id),
  });
}

function useInvalidateSalesExchangeQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_META_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_DETAIL_KEY] });
  };
}

export function useCreateSalesExchangeDraft() {
  const invalidate = useInvalidateSalesExchangeQueries();
  return useMutation({
    mutationFn: (payload: SalesExchangeUpsertPayload) => createSalesExchangeDraft(payload),
    onSuccess: () => {
      invalidate();
      toast.success("销售换货草稿已保存");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmNewSalesExchangeOrder() {
  const invalidate = useInvalidateSalesExchangeQueries();
  return useMutation({
    mutationFn: (payload: SalesExchangeUpsertPayload) => confirmNewSalesExchangeOrder(payload),
    onSuccess: () => {
      invalidate();
      toast.success("销售换货已完成");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateSalesExchangeDraft() {
  const invalidate = useInvalidateSalesExchangeQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: SalesExchangeUpsertPayload }) =>
      updateSalesExchangeDraft(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("销售换货草稿已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmExistingSalesExchangeOrder() {
  const invalidate = useInvalidateSalesExchangeQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: SalesExchangeUpsertPayload }) =>
      confirmExistingSalesExchangeOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("销售换货已完成");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteSalesExchangeDraft() {
  const invalidate = useInvalidateSalesExchangeQueries();
  return useMutation({
    mutationFn: deleteSalesExchangeDraft,
    onSuccess: () => {
      invalidate();
      toast.success("销售换货草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
