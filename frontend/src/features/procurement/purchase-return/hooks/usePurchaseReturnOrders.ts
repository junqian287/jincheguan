"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  confirmExistingPurchaseReturnOrder,
  confirmNewPurchaseReturnOrder,
  createPurchaseReturnDraft,
  deletePurchaseReturnDraft,
  fetchPurchaseReturnMeta,
  fetchPurchaseReturnVehicleOptions,
  fetchPurchaseReturnOrders,
  fetchPurchaseReturnStats,
  getPurchaseReturnOrder,
  updatePurchaseReturnDraft,
  voidPurchaseReturnOrder,
  type PurchaseReturnUpsertPayload,
} from "@/features/procurement/purchase-return/api/purchase-return";
import type { PurchaseReturnFilters } from "@/features/procurement/purchase-return/types/purchase-return";

export const PURCHASE_RETURN_ORDERS_KEY = "purchaseReturnOrders";
export const PURCHASE_RETURN_STATS_KEY = "purchaseReturnStats";
export const PURCHASE_RETURN_META_KEY = "purchaseReturnMeta";
export const PURCHASE_RETURN_DETAIL_KEY = "purchaseReturnDetail";
export const PURCHASE_RETURN_VEHICLE_OPTIONS_KEY = "purchaseReturnVehicleOptions";
export const PURCHASE_RETURN_PRODUCT_OPTIONS_KEY = "purchaseReturnProductOptions";

export function usePurchaseReturnOrders(filters: Partial<PurchaseReturnFilters>, enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_RETURN_ORDERS_KEY, filters],
    queryFn: () => fetchPurchaseReturnOrders(filters),
    enabled,
  });
}

export function usePurchaseReturnStats(enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_RETURN_STATS_KEY],
    queryFn: fetchPurchaseReturnStats,
    enabled,
    staleTime: 15_000,
  });
}

export function usePurchaseReturnMeta(enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_RETURN_META_KEY],
    queryFn: fetchPurchaseReturnMeta,
    enabled,
    staleTime: 30_000,
  });
}

export function usePurchaseReturnVehicleOptions(search: string, enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_RETURN_VEHICLE_OPTIONS_KEY, search.trim()],
    queryFn: () => fetchPurchaseReturnVehicleOptions(search),
    enabled,
    staleTime: 30_000,
  });
}

export function usePurchaseReturnOrder(id: string | null, enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_RETURN_DETAIL_KEY, id],
    queryFn: () => getPurchaseReturnOrder(id as string),
    enabled: enabled && Boolean(id),
  });
}

export function useCreatePurchaseReturnDraft() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: PurchaseReturnUpsertPayload) => createPurchaseReturnDraft(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_ORDERS_KEY] });
      qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_STATS_KEY] });
      qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_META_KEY] });
      toast.success("采购退货草稿已保存");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmNewPurchaseReturnOrder() {
  const invalidate = useInvalidatePurchaseReturnQueries();
  return useMutation({
    mutationFn: (payload: PurchaseReturnUpsertPayload) => confirmNewPurchaseReturnOrder(payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购退货已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

function useInvalidatePurchaseReturnQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_META_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_DETAIL_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_VEHICLE_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_PRODUCT_OPTIONS_KEY] });
  };
}

export function useUpdatePurchaseReturnDraft() {
  const invalidate = useInvalidatePurchaseReturnQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PurchaseReturnUpsertPayload }) =>
      updatePurchaseReturnDraft(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购退货草稿已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmExistingPurchaseReturnOrder() {
  const invalidate = useInvalidatePurchaseReturnQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PurchaseReturnUpsertPayload }) =>
      confirmExistingPurchaseReturnOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购退货已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeletePurchaseReturnDraft() {
  const invalidate = useInvalidatePurchaseReturnQueries();
  return useMutation({
    mutationFn: deletePurchaseReturnDraft,
    onSuccess: () => {
      invalidate();
      toast.success("采购退货草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useVoidPurchaseReturnOrder() {
  const invalidate = useInvalidatePurchaseReturnQueries();
  return useMutation({
    mutationFn: voidPurchaseReturnOrder,
    onSuccess: () => {
      invalidate();
      toast.success("采购退货已作废");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
