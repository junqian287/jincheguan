"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import type {
  VehicleFilters,
  VehicleTypeDefinition,
} from "@/features/catalog/inventory/types/vehicle";
import type { VehicleFormValues } from "@/features/catalog/inventory/schemas/vehicle";
import {
  createVehicle,
  createVehicleType,
  deleteVehicleType,
  deleteVehicle,
  fetchBrands,
  fetchStockStats,
  fetchVehicleUnitByFrameNumber,
  transferVehicleUnits,
  stocktakeVehicleSku,
  fetchVehicleUnits,
  fetchVehicleTypes,
  fetchVehicles,
  uploadVehicleImage,
  updateVehicle,
  reorderVehicleTypes,
  updateVehicleType,
} from "@/features/catalog/inventory/api/vehicles";

export const VEHICLES_KEY = "vehicles";
export const BRANDS_KEY = "brands";
export const VEHICLE_TYPES_KEY = "vehicleTypes";
export const STOCK_STATS_KEY = "stockStats";
export const VEHICLE_UNITS_KEY = "vehicleUnits";
export const VEHICLE_UNIT_LOOKUP_KEY = "vehicleUnitLookup";
export const VEHICLE_COLOR_SUGGESTIONS_KEY = "vehicleColorSuggestions";

export function useBrands(productType?: string) {
  return useQuery({
    queryKey: [BRANDS_KEY, productType ?? "default"],
    queryFn: () => fetchBrands(productType),
    staleTime: 30_000,
  });
}

export function useVehicles(filters: Partial<VehicleFilters>, enabled = true) {
  return useQuery({
    queryKey: [VEHICLES_KEY, filters],
    queryFn: () => fetchVehicles(filters),
    enabled,
  });
}

export function useVehicleColorSuggestions(
  filters: Partial<VehicleFilters>,
  enabled = true
) {
  return useQuery({
    queryKey: [VEHICLE_COLOR_SUGGESTIONS_KEY, filters],
    queryFn: () => fetchVehicles(filters),
    enabled,
    staleTime: 30_000,
  });
}

export function useVehicleTypes() {
  return useQuery({
    queryKey: [VEHICLE_TYPES_KEY],
    queryFn: fetchVehicleTypes,
    staleTime: 30_000,
  });
}

export function useCreateVehicle() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: createVehicle,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [VEHICLES_KEY] });
      qc.invalidateQueries({ queryKey: [BRANDS_KEY] });
      toast.success("商品已添加");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateVehicle() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<VehicleFormValues> }) =>
      updateVehicle(id, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [VEHICLES_KEY] });
      qc.invalidateQueries({ queryKey: [BRANDS_KEY] });
      toast.success("商品已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteVehicle() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteVehicle,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [VEHICLES_KEY] });
      qc.invalidateQueries({ queryKey: [BRANDS_KEY] });
      toast.success("商品已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useStockStats() {
  return useQuery({
    queryKey: [STOCK_STATS_KEY],
    queryFn: fetchStockStats,
    staleTime: 15_000,
  });
}

export function useVehicleUnits(vehicleId: string | null, enabled = true) {
  return useQuery({
    queryKey: [VEHICLE_UNITS_KEY, vehicleId],
    queryFn: () => fetchVehicleUnits(vehicleId as string),
    enabled: enabled && Boolean(vehicleId),
  });
}

export function useVehicleUnitLookup(frameNumber: string, enabled = true) {
  const normalizedFrameNumber = frameNumber.trim().toUpperCase();
  return useQuery({
    queryKey: [VEHICLE_UNIT_LOOKUP_KEY, normalizedFrameNumber],
    queryFn: () => fetchVehicleUnitByFrameNumber(normalizedFrameNumber),
    enabled: enabled && normalizedFrameNumber.length > 0,
    retry: false,
  });
}

export function useTransferVehicleUnits(vehicleId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { frame_numbers: string[]; target_warehouse_name: string; remark?: string }) =>
      transferVehicleUnits(vehicleId as string, payload),
    onSuccess: (_, payload) => {
      qc.invalidateQueries({ queryKey: [VEHICLE_UNITS_KEY, vehicleId] });
      qc.invalidateQueries({ queryKey: [VEHICLES_KEY] });
      qc.invalidateQueries({ queryKey: [STOCK_STATS_KEY] });
      toast.success(`已调拨 ${payload.frame_numbers.length} 台车辆`);
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useStocktakeVehicleSku(vehicleId: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { sku_id: string; actual_quantity: number; frame_numbers?: string[]; remark?: string }) =>
      stocktakeVehicleSku(vehicleId as string, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [VEHICLE_UNITS_KEY, vehicleId] });
      qc.invalidateQueries({ queryKey: [VEHICLES_KEY] });
      qc.invalidateQueries({ queryKey: [STOCK_STATS_KEY] });
      toast.success("库存盘点已生效");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUploadVehicleImage() {
  return useMutation({
    mutationFn: async (file: File) => {
      const { access_url } = await uploadVehicleImage(file);
      return access_url;
    },
    onError: (err: Error) => toast.error(`图片上传失败：${err.message}`),
  });
}

function invalidateVehicleTypes(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ queryKey: [VEHICLE_TYPES_KEY] });
  qc.invalidateQueries({ queryKey: [VEHICLES_KEY] });
}

export function useCreateVehicleType() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: createVehicleType,
    onSuccess: () => {
      invalidateVehicleTypes(qc);
      toast.success("车型分类已创建");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateVehicleType() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) => updateVehicleType(id, name),
    onSuccess: () => {
      invalidateVehicleTypes(qc);
      toast.success("车型分类已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteVehicleType() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteVehicleType,
    onSuccess: () => {
      invalidateVehicleTypes(qc);
      toast.success("车型分类已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useReorderVehicleTypes() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (items: Array<Pick<VehicleTypeDefinition, "id" | "sort_order">>) =>
      reorderVehicleTypes(items),
    onSuccess: () => {
      invalidateVehicleTypes(qc);
      toast.success("分类顺序已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
