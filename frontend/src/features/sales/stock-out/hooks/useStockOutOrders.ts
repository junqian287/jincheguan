"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  confirmExistingStockOutOrder,
  confirmNewStockOutOrder,
  createStockOutDraft,
  deleteStockOutDraft,
  fetchStockOutMeta,
  fetchStockOutOrders,
  fetchStockOutStats,
  fetchStockOutVehicleOptions,
  getStockOutOrder,
  updateStockOutDraft,
  voidStockOutOrder,
  type StockOutUpsertPayload,
} from "@/features/sales/stock-out/api/stock-out";
import type { SalesBusinessType } from "@/features/sales/lib/business";
import {
  STOCK_STATS_KEY,
  VEHICLES_KEY,
} from "@/features/catalog/inventory/hooks/useVehicles";
import type { StockOutFilters } from "@/features/sales/stock-out/types/stock-out";

export const STOCK_OUT_ORDERS_KEY = "stockOutOrders";
export const STOCK_OUT_STATS_KEY = "stockOutStats";
export const STOCK_OUT_META_KEY = "stockOutMeta";
export const STOCK_OUT_DETAIL_KEY = "stockOutDetail";
export const STOCK_OUT_VEHICLE_OPTIONS_KEY = "stockOutVehicleOptions";
export const STOCK_OUT_PRODUCT_OPTIONS_KEY = "stockOutProductOptions";
export const STOCK_OUT_FRAME_OPTIONS_KEY = "stockOutFrameOptions";

export function useStockOutOrders(filters: Partial<StockOutFilters>) {
  return useQuery({
    queryKey: [STOCK_OUT_ORDERS_KEY, filters],
    queryFn: () => fetchStockOutOrders(filters),
  });
}

export function useStockOutStats(businessType?: SalesBusinessType) {
  return useQuery({
    queryKey: [STOCK_OUT_STATS_KEY, businessType ?? "all"],
    queryFn: () => fetchStockOutStats(businessType),
    staleTime: 15_000,
  });
}

export function useStockOutMeta(businessType?: SalesBusinessType) {
  return useQuery({
    queryKey: [STOCK_OUT_META_KEY, businessType ?? "all"],
    queryFn: () => fetchStockOutMeta(businessType),
    staleTime: 30_000,
  });
}

export function useStockOutVehicleOptions(search: string, enabled = true) {
  return useQuery({
    queryKey: [STOCK_OUT_VEHICLE_OPTIONS_KEY, search.trim()],
    queryFn: () => fetchStockOutVehicleOptions(search),
    enabled,
    staleTime: 30_000,
  });
}

export function useStockOutOrder(id: string | null) {
  return useQuery({
    queryKey: [STOCK_OUT_DETAIL_KEY, id],
    queryFn: () => getStockOutOrder(id as string),
    enabled: Boolean(id),
  });
}

function useInvalidateStockOutQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [STOCK_OUT_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_OUT_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_OUT_META_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_OUT_DETAIL_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_OUT_VEHICLE_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_OUT_PRODUCT_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_OUT_FRAME_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [VEHICLES_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_STATS_KEY] });
  };
}

export function useCreateStockOutDraft() {
  const invalidate = useInvalidateStockOutQueries();
  return useMutation({
    mutationFn: (payload: StockOutUpsertPayload) => createStockOutDraft(payload),
    onSuccess: () => {
      invalidate();
      toast.success("草稿已保存");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateStockOutDraft() {
  const invalidate = useInvalidateStockOutQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: StockOutUpsertPayload }) =>
      updateStockOutDraft(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("草稿已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmNewStockOutOrder() {
  const invalidate = useInvalidateStockOutQueries();
  return useMutation({
    mutationFn: (payload: StockOutUpsertPayload) => confirmNewStockOutOrder(payload),
    onSuccess: () => {
      invalidate();
      toast.success("出库已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmExistingStockOutOrder() {
  const invalidate = useInvalidateStockOutQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: StockOutUpsertPayload }) =>
      confirmExistingStockOutOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("出库已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteStockOutDraft() {
  const invalidate = useInvalidateStockOutQueries();
  return useMutation({
    mutationFn: deleteStockOutDraft,
    onSuccess: () => {
      invalidate();
      toast.success("草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useVoidStockOutOrder() {
  const invalidate = useInvalidateStockOutQueries();
  return useMutation({
    mutationFn: voidStockOutOrder,
    onSuccess: () => {
      invalidate();
      toast.success("出库单已作废");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
