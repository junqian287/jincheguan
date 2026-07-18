"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  confirmExistingPurchaseExchangeOrder,
  confirmNewPurchaseExchangeOrder,
  createPurchaseExchangeDraft,
  deletePurchaseExchangeDraft,
  fetchPurchaseExchangeMeta,
  fetchPurchaseExchangeVehicleOptions,
  fetchPurchaseExchangeOrders,
  fetchPurchaseExchangeStats,
  getPurchaseExchangeOrder,
  updatePurchaseExchangeDraft,
  voidPurchaseExchangeOrder,
  type PurchaseExchangeUpsertPayload,
} from "@/features/procurement/purchase-exchange/api/purchase-exchange";
import type { PurchaseExchangeFilters } from "@/features/procurement/purchase-exchange/types/purchase-exchange";

export const PURCHASE_EXCHANGE_ORDERS_KEY = "purchaseExchangeOrders";
export const PURCHASE_EXCHANGE_STATS_KEY = "purchaseExchangeStats";
export const PURCHASE_EXCHANGE_META_KEY = "purchaseExchangeMeta";
export const PURCHASE_EXCHANGE_DETAIL_KEY = "purchaseExchangeDetail";
export const PURCHASE_EXCHANGE_VEHICLE_OPTIONS_KEY = "purchaseExchangeVehicleOptions";
export const PURCHASE_EXCHANGE_PRODUCT_OPTIONS_KEY = "purchaseExchangeProductOptions";

export function usePurchaseExchangeOrders(filters: Partial<PurchaseExchangeFilters>, enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_EXCHANGE_ORDERS_KEY, filters],
    queryFn: () => fetchPurchaseExchangeOrders(filters),
    enabled,
  });
}

export function usePurchaseExchangeStats(enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_EXCHANGE_STATS_KEY],
    queryFn: fetchPurchaseExchangeStats,
    enabled,
    staleTime: 15_000,
  });
}

export function usePurchaseExchangeMeta(enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_EXCHANGE_META_KEY],
    queryFn: fetchPurchaseExchangeMeta,
    enabled,
    staleTime: 30_000,
  });
}

export function usePurchaseExchangeVehicleOptions(search: string, enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_EXCHANGE_VEHICLE_OPTIONS_KEY, search.trim()],
    queryFn: () => fetchPurchaseExchangeVehicleOptions(search),
    enabled,
    staleTime: 30_000,
  });
}

export function usePurchaseExchangeOrder(id: string | null, enabled = true) {
  return useQuery({
    queryKey: [PURCHASE_EXCHANGE_DETAIL_KEY, id],
    queryFn: () => getPurchaseExchangeOrder(id as string),
    enabled: enabled && Boolean(id),
  });
}

function useInvalidatePurchaseExchangeQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [PURCHASE_EXCHANGE_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_EXCHANGE_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_EXCHANGE_META_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_EXCHANGE_DETAIL_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_EXCHANGE_VEHICLE_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_EXCHANGE_PRODUCT_OPTIONS_KEY] });
  };
}

export function useCreatePurchaseExchangeDraft() {
  const invalidate = useInvalidatePurchaseExchangeQueries();
  return useMutation({
    mutationFn: (payload: PurchaseExchangeUpsertPayload) => createPurchaseExchangeDraft(payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购换货草稿已保存");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdatePurchaseExchangeDraft() {
  const invalidate = useInvalidatePurchaseExchangeQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PurchaseExchangeUpsertPayload }) =>
      updatePurchaseExchangeDraft(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购换货草稿已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmNewPurchaseExchangeOrder() {
  const invalidate = useInvalidatePurchaseExchangeQueries();
  return useMutation({
    mutationFn: (payload: PurchaseExchangeUpsertPayload) => confirmNewPurchaseExchangeOrder(payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购换货已完成");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmExistingPurchaseExchangeOrder() {
  const invalidate = useInvalidatePurchaseExchangeQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PurchaseExchangeUpsertPayload }) =>
      confirmExistingPurchaseExchangeOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("采购换货已完成");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeletePurchaseExchangeDraft() {
  const invalidate = useInvalidatePurchaseExchangeQueries();
  return useMutation({
    mutationFn: deletePurchaseExchangeDraft,
    onSuccess: () => {
      invalidate();
      toast.success("采购换货草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useVoidPurchaseExchangeOrder() {
  const invalidate = useInvalidatePurchaseExchangeQueries();
  return useMutation({
    mutationFn: voidPurchaseExchangeOrder,
    onSuccess: () => {
      invalidate();
      toast.success("采购换货已作废");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
