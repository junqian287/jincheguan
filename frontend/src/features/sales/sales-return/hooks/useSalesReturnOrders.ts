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
  fetchSalesReturnReturnableOrders,
  fetchSalesReturnStats,
  getSalesReturnOrder,
  updateSalesReturnDraft,
  voidSalesReturnOrder,
  type SalesReturnUpsertPayload,
} from "@/features/sales/sales-return/api/sales-return";
import type { SalesBusinessType } from "@/features/sales/lib/business";
import type { SalesReturnFilters } from "@/features/sales/sales-return/types/sales-return";

export const SALES_RETURN_ORDERS_KEY = "salesReturnOrders";
export const SALES_RETURN_STATS_KEY = "salesReturnStats";
export const SALES_RETURN_META_KEY = "salesReturnMeta";
export const SALES_RETURN_DETAIL_KEY = "salesReturnDetail";
export const SALES_RETURN_RETURNABLE_ORDERS_KEY = "salesReturnReturnableOrders";

export function useSalesReturnOrders(
  filters: Partial<SalesReturnFilters>,
  businessType?: SalesBusinessType,
  enabled = true
) {
  return useQuery({
    queryKey: [SALES_RETURN_ORDERS_KEY, businessType ?? "all", filters],
    queryFn: () => fetchSalesReturnOrders(filters, businessType),
    enabled,
  });
}

export function useSalesReturnStats(businessType?: SalesBusinessType, enabled = true) {
  return useQuery({
    queryKey: [SALES_RETURN_STATS_KEY, businessType ?? "all"],
    queryFn: () => fetchSalesReturnStats(businessType),
    enabled,
    staleTime: 15_000,
  });
}

export function useSalesReturnMeta(businessType?: SalesBusinessType, enabled = true) {
  return useQuery({
    queryKey: [SALES_RETURN_META_KEY, businessType ?? "all"],
    queryFn: () => fetchSalesReturnMeta(businessType),
    enabled,
    staleTime: 30_000,
  });
}

export function useSalesReturnReturnableOrders(
  customerName?: string,
  businessType?: SalesBusinessType,
  enabled = true
) {
  return useQuery({
    queryKey: [SALES_RETURN_RETURNABLE_ORDERS_KEY, businessType ?? "all", customerName ?? ""],
    queryFn: () => fetchSalesReturnReturnableOrders(customerName as string, businessType),
    enabled: enabled && Boolean(customerName),
    staleTime: 10_000,
  });
}

export function useSalesReturnOrder(id: string | null, enabled = true) {
  return useQuery({
    queryKey: [SALES_RETURN_DETAIL_KEY, id],
    queryFn: () => getSalesReturnOrder(id as string),
    enabled: enabled && Boolean(id),
  });
}

function useInvalidateSalesReturnQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [SALES_RETURN_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_META_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_RETURNABLE_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_DETAIL_KEY] });
  };
}

export function useCreateSalesReturnDraft() {
  const invalidate = useInvalidateSalesReturnQueries();
  return useMutation({
    mutationFn: (payload: SalesReturnUpsertPayload) => createSalesReturnDraft(payload),
    onSuccess: () => {
      invalidate();
      toast.success("退货草稿已保存");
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
      toast.success("退货已确认");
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
      toast.success("退货草稿已更新");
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
      toast.success("退货已确认");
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
      toast.success("退货草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useVoidSalesReturnOrder() {
  const invalidate = useInvalidateSalesReturnQueries();
  return useMutation({
    mutationFn: voidSalesReturnOrder,
    onSuccess: () => {
      invalidate();
      toast.success("退货单已作废");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
