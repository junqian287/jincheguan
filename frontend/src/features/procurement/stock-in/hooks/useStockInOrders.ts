"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  confirmExistingStockInOrder,
  confirmNewStockInOrder,
  createStockInDraft,
  deleteStockInDraft,
  approveStockInOrder,
  fetchStockInMeta,
  fetchStockInVehicleOptions,
  fetchStockInOrders,
  fetchStockInStats,
  getStockInOrder,
  rejectStockInOrder,
  submitStockInOrder,
  updateStockInDraft,
  type StockInUpsertPayload,
} from "@/features/procurement/stock-in/api/stock-in";
import {
  STOCK_STATS_KEY,
  VEHICLES_KEY,
} from "@/features/catalog/inventory/hooks/useVehicles";
import type { StockInFilters } from "@/features/procurement/stock-in/types/stock-in";

export const STOCK_IN_ORDERS_KEY = "stockInOrders";
export const STOCK_IN_STATS_KEY = "stockInStats";
export const STOCK_IN_META_KEY = "stockInMeta";
export const STOCK_IN_DETAIL_KEY = "stockInDetail";
export const STOCK_IN_VEHICLE_OPTIONS_KEY = "stockInVehicleOptions";
export const STOCK_IN_PRODUCT_OPTIONS_KEY = "stockInProductOptions";

export function useStockInOrders(filters: Partial<StockInFilters>) {
  return useQuery({
    queryKey: [STOCK_IN_ORDERS_KEY, filters],
    queryFn: () => fetchStockInOrders(filters),
  });
}

export function useStockInStats() {
  return useQuery({
    queryKey: [STOCK_IN_STATS_KEY],
    queryFn: fetchStockInStats,
    staleTime: 15_000,
  });
}

export function useStockInMeta() {
  return useQuery({
    queryKey: [STOCK_IN_META_KEY],
    queryFn: fetchStockInMeta,
    staleTime: 30_000,
  });
}

export function useStockInVehicleOptions(search: string, enabled = true) {
  return useQuery({
    queryKey: [STOCK_IN_VEHICLE_OPTIONS_KEY, search.trim()],
    queryFn: () => fetchStockInVehicleOptions(search),
    enabled,
    staleTime: 30_000,
  });
}

export function useStockInOrder(id: string | null) {
  return useQuery({
    queryKey: [STOCK_IN_DETAIL_KEY, id],
    queryFn: () => getStockInOrder(id as string),
    enabled: Boolean(id),
  });
}

function useInvalidateStockInQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [STOCK_IN_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_IN_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_IN_META_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_IN_DETAIL_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_IN_VEHICLE_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_IN_PRODUCT_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: ["dashboardOverview"] });
    qc.invalidateQueries({ queryKey: [VEHICLES_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_STATS_KEY] });
  };
}

export function useCreateStockInDraft() {
  const invalidate = useInvalidateStockInQueries();
  return useMutation({
    mutationFn: (payload: StockInUpsertPayload) => createStockInDraft(payload),
    onSuccess: () => {
      invalidate();
      toast.success("草稿已保存");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateStockInDraft() {
  const invalidate = useInvalidateStockInQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: StockInUpsertPayload }) =>
      updateStockInDraft(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("草稿已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmNewStockInOrder() {
  const invalidate = useInvalidateStockInQueries();
  return useMutation({
    mutationFn: (payload: StockInUpsertPayload) => confirmNewStockInOrder(payload),
    onSuccess: () => {
      invalidate();
      toast.success("入库已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useConfirmExistingStockInOrder() {
  const invalidate = useInvalidateStockInQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload?: StockInUpsertPayload }) =>
      confirmExistingStockInOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("入库已确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useSubmitStockInOrder() {
  const invalidate = useInvalidateStockInQueries();
  return useMutation({
    mutationFn: (id: string) => submitStockInOrder(id),
    onSuccess: () => {
      invalidate();
      toast.success("入库单已提交，等待审核");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useApproveStockInOrder() {
  const invalidate = useInvalidateStockInQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: StockInUpsertPayload }) =>
      approveStockInOrder(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("入库已审核并确认");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useRejectStockInOrder() {
  const invalidate = useInvalidateStockInQueries();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => rejectStockInOrder(id, reason),
    onSuccess: () => {
      invalidate();
      toast.success("入库单已驳回");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteStockInDraft() {
  const invalidate = useInvalidateStockInQueries();
  return useMutation({
    mutationFn: deleteStockInDraft,
    onSuccess: () => {
      invalidate();
      toast.success("草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
