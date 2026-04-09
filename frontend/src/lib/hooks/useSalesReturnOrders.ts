"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  confirmExistingSalesReturnOrder,
  confirmNewSalesReturnOrder,
  createSalesReturnDraft,
  deleteSalesReturnDraft,
  fetchSalesReturnMeta,
  fetchSalesReturnOrders,
  fetchSalesReturnStats,
  getSalesReturnOrder,
  updateSalesReturnDraft,
  type SalesReturnUpsertPayload,
} from "@/lib/api/sales-return";
import type { SalesReturnFilters } from "@/types/sales-return";

export const SALES_RETURN_ORDERS_KEY = "salesReturnOrders";
export const SALES_RETURN_STATS_KEY = "salesReturnStats";
export const SALES_RETURN_META_KEY = "salesReturnMeta";
export const SALES_RETURN_DETAIL_KEY = "salesReturnDetail";

export function useSalesReturnOrders(filters: Partial<SalesReturnFilters>) {
  return useQuery({
    queryKey: [SALES_RETURN_ORDERS_KEY, filters],
    queryFn: () => fetchSalesReturnOrders(filters),
  });
}

export function useSalesReturnStats() {
  return useQuery({
    queryKey: [SALES_RETURN_STATS_KEY],
    queryFn: fetchSalesReturnStats,
    staleTime: 15_000,
  });
}

export function useSalesReturnMeta(customerName?: string) {
  return useQuery({
    queryKey: [SALES_RETURN_META_KEY, customerName ?? ""],
    queryFn: () => fetchSalesReturnMeta(customerName),
    staleTime: 30_000,
  });
}

export function useSalesReturnOrder(id: string | null) {
  return useQuery({
    queryKey: [SALES_RETURN_DETAIL_KEY, id],
    queryFn: () => getSalesReturnOrder(id as string),
    enabled: Boolean(id),
  });
}

function useInvalidateSalesReturnQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [SALES_RETURN_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_META_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_DETAIL_KEY] });
  };
}

export function useCreateSalesReturnDraft() {
  const invalidate = useInvalidateSalesReturnQueries();
  return useMutation({
    mutationFn: (payload: SalesReturnUpsertPayload) => createSalesReturnDraft(payload),
    onSuccess: () => {
      invalidate();
      toast.success("销售退货草稿已保存");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmNewSalesReturnOrder() {
  const invalidate = useInvalidateSalesReturnQueries();
  return useMutation({
    mutationFn: (payload: SalesReturnUpsertPayload) => confirmNewSalesReturnOrder(payload),
    onSuccess: () => {
      invalidate();
      toast.success("销售退货已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateSalesReturnDraft() {
  const invalidate = useInvalidateSalesReturnQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: SalesReturnUpsertPayload }) =>
      updateSalesReturnDraft(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("销售退货草稿已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmExistingSalesReturnOrder() {
  const invalidate = useInvalidateSalesReturnQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: SalesReturnUpsertPayload }) =>
      confirmExistingSalesReturnOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("销售退货已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteSalesReturnDraft() {
  const invalidate = useInvalidateSalesReturnQueries();
  return useMutation({
    mutationFn: deleteSalesReturnDraft,
    onSuccess: () => {
      invalidate();
      toast.success("销售退货草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
