"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import type { VehicleFilters, VehicleTypeOrderItem } from "@/types/vehicle";
import type { VehicleFormValues } from "@/lib/schemas/vehicle";
import {
  createVehicle,
  deleteVehicle,
  fetchBrands,
  fetchStockStats,
  fetchVehicleUnits,
  fetchVehicleTypeOrders,
  fetchVehicles,
  uploadVehicleImage,
  updateVehicle,
  updateVehicleTypeOrders,
} from "@/lib/api/vehicles";

export const VEHICLES_KEY = "vehicles";
export const BRANDS_KEY = "brands";
export const VEHICLE_TYPE_ORDERS_KEY = "vehicleTypeOrders";
export const STOCK_STATS_KEY = "stockStats";
export const VEHICLE_UNITS_KEY = "vehicleUnits";
export const VEHICLE_COLOR_SUGGESTIONS_KEY = "vehicleColorSuggestions";

export function useBrands() {
  return useQuery({
    queryKey: [BRANDS_KEY],
    queryFn: fetchBrands,
    staleTime: 30_000,
  });
}

export function useVehicles(filters: Partial<VehicleFilters>) {
  return useQuery({
    queryKey: [VEHICLES_KEY, filters],
    queryFn: () => fetchVehicles(filters),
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

export function useVehicleTypeOrders() {
  return useQuery({
    queryKey: [VEHICLE_TYPE_ORDERS_KEY],
    queryFn: fetchVehicleTypeOrders,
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
      toast.success("车型已添加");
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
      toast.success("车型已更新");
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
      toast.success("车型已删除");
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

export function useUploadVehicleImage() {
  return useMutation({
    mutationFn: async (file: File) => {
      const { public_url } = await uploadVehicleImage(file);
      return public_url;
    },
    onError: (err: Error) => toast.error(`图片上传失败：${err.message}`),
  });
}

export function useUpdateVehicleTypeOrders() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (items: Array<Pick<VehicleTypeOrderItem, "key" | "sort_order">>) =>
      updateVehicleTypeOrders(items),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [VEHICLE_TYPE_ORDERS_KEY] });
      toast.success("分类顺序已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
