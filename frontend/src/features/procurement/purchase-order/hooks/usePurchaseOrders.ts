"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  confirmExistingPurchaseOrder,
  confirmNewPurchaseOrder,
  createPurchaseOrderDraft,
  deletePurchaseOrderDraft,
  fetchPurchaseOrderMeta,
  fetchPurchaseOrderVehicleOptions,
  fetchPurchaseOrders,
  fetchPurchaseOrderStats,
  getPurchaseOrder,
  markPurchaseOrderInbound,
  updatePurchaseOrderDraft,
  voidPurchaseOrder,
  type PurchaseOrderUpsertPayload,
} from "@/features/procurement/purchase-order/api/purchase-order";
import {
  FINANCIAL_META_KEY,
  FINANCIAL_RECORDS_KEY,
  FINANCIAL_STATS_KEY,
} from "@/features/finance/hooks/useFinancialRecords";
import type { PurchaseOrderFilters } from "@/features/procurement/purchase-order/types/purchase-order";

export const PURCHASE_ORDERS_KEY = "purchaseOrders";
export const PURCHASE_ORDER_STATS_KEY = "purchaseOrderStats";
export const PURCHASE_ORDER_META_KEY = "purchaseOrderMeta";
export const PURCHASE_ORDER_DETAIL_KEY = "purchaseOrderDetail";
export const PURCHASE_ORDER_VEHICLE_OPTIONS_KEY = "purchaseOrderVehicleOptions";
export const PURCHASE_ORDER_PRODUCT_OPTIONS_KEY = "purchaseOrderProductOptions";

export function usePurchaseOrders(filters: Partial<PurchaseOrderFilters>) {
  return useQuery({
    queryKey: [PURCHASE_ORDERS_KEY, filters],
    queryFn: () => fetchPurchaseOrders(filters),
  });
}

export function usePurchaseOrderStats() {
  return useQuery({
    queryKey: [PURCHASE_ORDER_STATS_KEY],
    queryFn: fetchPurchaseOrderStats,
    staleTime: 15_000,
  });
}

export function usePurchaseOrderMeta() {
  return useQuery({
    queryKey: [PURCHASE_ORDER_META_KEY],
    queryFn: fetchPurchaseOrderMeta,
    staleTime: 30_000,
  });
}

export function usePurchaseOrderVehicleOptions(search: string, enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_ORDER_VEHICLE_OPTIONS_KEY, search.trim()],
    queryFn: () => fetchPurchaseOrderVehicleOptions(search),
    enabled,
    staleTime: 30_000,
  });
}

export function usePurchaseOrder(id: string | null) {
  return useQuery({
    queryKey: [PURCHASE_ORDER_DETAIL_KEY, id],
    queryFn: () => getPurchaseOrder(id as string),
    enabled: Boolean(id),
  });
}

function useInvalidatePurchaseOrderQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [PURCHASE_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_ORDER_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_ORDER_META_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_ORDER_DETAIL_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_ORDER_VEHICLE_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_ORDER_PRODUCT_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_RECORDS_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_META_KEY] });
    qc.invalidateQueries({ queryKey: [FINANCIAL_STATS_KEY] });
  };
}

export function useCreatePurchaseOrderDraft() {
  const invalidate = useInvalidatePurchaseOrderQueries();
  return useMutation({
    mutationFn: (payload: PurchaseOrderUpsertPayload) => createPurchaseOrderDraft(payload),
    onSuccess: () => {
      invalidate();
      toast.success("下单草稿已保存");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdatePurchaseOrderDraft() {
  const invalidate = useInvalidatePurchaseOrderQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PurchaseOrderUpsertPayload }) =>
      updatePurchaseOrderDraft(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("下单草稿已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmNewPurchaseOrder() {
  const invalidate = useInvalidatePurchaseOrderQueries();
  return useMutation({
    mutationFn: (payload: PurchaseOrderUpsertPayload) => confirmNewPurchaseOrder(payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购下单已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmExistingPurchaseOrder() {
  const invalidate = useInvalidatePurchaseOrderQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PurchaseOrderUpsertPayload }) =>
      confirmExistingPurchaseOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购下单已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeletePurchaseOrderDraft() {
  const invalidate = useInvalidatePurchaseOrderQueries();
  return useMutation({
    mutationFn: deletePurchaseOrderDraft,
    onSuccess: () => {
      invalidate();
      toast.success("下单草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useVoidPurchaseOrder() {
  const invalidate = useInvalidatePurchaseOrderQueries();
  return useMutation({
    mutationFn: voidPurchaseOrder,
    onSuccess: () => {
      invalidate();
      toast.success("采购下单已作废");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useMarkPurchaseOrderInbound() {
  const invalidate = useInvalidatePurchaseOrderQueries();
  return useMutation({
    mutationFn: markPurchaseOrderInbound,
    onSuccess: () => {
      invalidate();
      toast.success("采购下单已标记为已入库");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
