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
  type StockOutUpsertPayload,
} from "@/features/sales/stock-out/api/stock-out";
import type { SalesBusinessType } from "@/features/sales/lib/business";
import {
  STOCK_STATS_KEY,
  VEHICLES_KEY,
} from "@/features/catalog/inventory/hooks/useVehicles";
import {
  getStockOutInvalidationKeys,
  STOCK_OUT_DETAIL_KEY,
  STOCK_OUT_FRAME_OPTIONS_KEY,
  STOCK_OUT_META_KEY,
  STOCK_OUT_ORDERS_KEY,
  STOCK_OUT_PRODUCT_OPTIONS_KEY,
  STOCK_OUT_STATS_KEY,
  STOCK_OUT_VEHICLE_OPTIONS_KEY,
} from "@/features/sales/stock-out/lib/queryInvalidation";
import type { StockOutFilters } from "@/features/sales/stock-out/types/stock-out";

export {
  STOCK_OUT_DETAIL_KEY,
  STOCK_OUT_FRAME_OPTIONS_KEY,
  STOCK_OUT_META_KEY,
  STOCK_OUT_ORDERS_KEY,
  STOCK_OUT_PRODUCT_OPTIONS_KEY,
  STOCK_OUT_STATS_KEY,
  STOCK_OUT_VEHICLE_OPTIONS_KEY,
};

export function useStockOutOrders(filters: Partial<StockOutFilters>, enabled = true) {
  return useQuery({
    queryKey: [STOCK_OUT_ORDERS_KEY, filters],
    queryFn: () => fetchStockOutOrders(filters),
    enabled,
  });
}

export function useStockOutStats(businessType?: SalesBusinessType, enabled = true) {
  return useQuery({
    queryKey: [STOCK_OUT_STATS_KEY, businessType ?? "all"],
    queryFn: () => fetchStockOutStats(businessType),
    enabled,
    staleTime: 15_000,
  });
}

export function useStockOutMeta(businessType?: SalesBusinessType, enabled = true) {
  return useQuery({
    queryKey: [STOCK_OUT_META_KEY, businessType ?? "all"],
    queryFn: () => fetchStockOutMeta(businessType),
    enabled,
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

export function useStockOutOrder(id: string | null, enabled = true) {
  return useQuery({
    queryKey: [STOCK_OUT_DETAIL_KEY, id],
    queryFn: () => getStockOutOrder(id as string),
    enabled: enabled && Boolean(id),
  });
}

function useInvalidateStockOutQueries(scope: "draft" | "confirmed") {
  const qc = useQueryClient();
  return () => {
    for (const queryKey of getStockOutInvalidationKeys(scope, {
      vehicles: VEHICLES_KEY,
      stockStats: STOCK_STATS_KEY,
    })) {
      qc.invalidateQueries({ queryKey });
    }
  };
}

export function useCreateStockOutDraft() {
  const invalidate = useInvalidateStockOutQueries("draft");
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
  const invalidate = useInvalidateStockOutQueries("draft");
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
  const invalidate = useInvalidateStockOutQueries("confirmed");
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
  const invalidate = useInvalidateStockOutQueries("confirmed");
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload?: StockOutUpsertPayload }) =>
      confirmExistingStockOutOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("出库已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteStockOutDraft() {
  const invalidate = useInvalidateStockOutQueries("draft");
  return useMutation({
    mutationFn: deleteStockOutDraft,
    onSuccess: () => {
      invalidate();
      toast.success("草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
