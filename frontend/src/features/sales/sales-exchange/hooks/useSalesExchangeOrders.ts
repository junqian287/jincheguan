"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  confirmExistingSalesExchangeOrder,
  confirmNewSalesExchangeOrder,
  createSalesExchangeDraft,
  deleteSalesExchangeDraft,
  fetchSalesExchangeMeta,
  fetchSalesExchangeTargetVehicleOptions,
  fetchSalesExchangeOrders,
  fetchSalesExchangeStats,
  getSalesExchangeOrder,
  updateSalesExchangeDraft,
  voidSalesExchangeOrder,
  type SalesExchangeUpsertPayload,
} from "@/features/sales/sales-exchange/api/sales-exchange";
import type { SalesBusinessType } from "@/features/sales/lib/business";
import type { SalesExchangeFilters } from "@/features/sales/sales-exchange/types/sales-exchange";

export const SALES_EXCHANGE_ORDERS_KEY = "salesExchangeOrders";
export const SALES_EXCHANGE_STATS_KEY = "salesExchangeStats";
export const SALES_EXCHANGE_META_KEY = "salesExchangeMeta";
export const SALES_EXCHANGE_DETAIL_KEY = "salesExchangeDetail";
export const SALES_EXCHANGE_TARGET_VEHICLE_OPTIONS_KEY = "salesExchangeTargetVehicleOptions";
export const SALES_EXCHANGE_TARGET_PRODUCT_OPTIONS_KEY = "salesExchangeTargetProductOptions";
export const SALES_EXCHANGE_TARGET_FRAME_OPTIONS_KEY = "salesExchangeTargetFrameOptions";

export function useSalesExchangeOrders(
  filters: Partial<SalesExchangeFilters>,
  businessType?: SalesBusinessType,
  enabled = true
) {
  return useQuery({
    queryKey: [SALES_EXCHANGE_ORDERS_KEY, businessType ?? "all", filters],
    queryFn: () => fetchSalesExchangeOrders(filters, businessType),
    enabled,
  });
}

export function useSalesExchangeStats(businessType?: SalesBusinessType, enabled = true) {
  return useQuery({
    queryKey: [SALES_EXCHANGE_STATS_KEY, businessType ?? "all"],
    queryFn: () => fetchSalesExchangeStats(businessType),
    enabled,
    staleTime: 15_000,
  });
}

export function useSalesExchangeMeta(businessType?: SalesBusinessType, enabled = true) {
  return useQuery({
    queryKey: [SALES_EXCHANGE_META_KEY, businessType ?? "all"],
    queryFn: () => fetchSalesExchangeMeta(businessType),
    enabled,
    staleTime: 30_000,
  });
}

export function useSalesExchangeTargetVehicleOptions(search: string, enabled = true) {
  return useQuery({
    queryKey: [SALES_EXCHANGE_TARGET_VEHICLE_OPTIONS_KEY, search.trim()],
    queryFn: () => fetchSalesExchangeTargetVehicleOptions(search),
    enabled,
    staleTime: 30_000,
  });
}

export function useSalesExchangeOrder(id: string | null, enabled = true) {
  return useQuery({
    queryKey: [SALES_EXCHANGE_DETAIL_KEY, id],
    queryFn: () => getSalesExchangeOrder(id as string),
    enabled: enabled && Boolean(id),
  });
}

function useInvalidateSalesExchangeQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_ORDERS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_META_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_DETAIL_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_TARGET_VEHICLE_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_TARGET_PRODUCT_OPTIONS_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_TARGET_FRAME_OPTIONS_KEY] });
  };
}

export function useCreateSalesExchangeDraft() {
  const invalidate = useInvalidateSalesExchangeQueries();
  return useMutation({
    mutationFn: (payload: SalesExchangeUpsertPayload) => createSalesExchangeDraft(payload),
    onSuccess: () => {
      invalidate();
      toast.success("换货草稿已保存");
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
      toast.success("换货已完成");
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
      toast.success("换货草稿已更新");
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
      toast.success("换货已完成");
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
      toast.success("换货草稿已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useVoidSalesExchangeOrder() {
  const invalidate = useInvalidateSalesExchangeQueries();
  return useMutation({
    mutationFn: voidSalesExchangeOrder,
    onSuccess: () => {
      invalidate();
      toast.success("换货单已作废");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
