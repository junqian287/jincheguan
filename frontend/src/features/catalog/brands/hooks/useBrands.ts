"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  createCatalogBrand,
  deleteCatalogBrand,
  fetchCatalogBrands,
  updateCatalogBrand,
} from "@/features/catalog/brands/api/brands";
import type {
  BrandCreatePayload,
  BrandStatusFilter,
  BrandUpdatePayload,
} from "@/features/catalog/brands/types/brand";

export const CATALOG_BRANDS_KEY = "catalogBrands";
export const LEGACY_BRANDS_KEY = "brands";

export function useCatalogBrands(options: {
  status?: BrandStatusFilter;
  search?: string;
  enabled?: boolean;
} = {}) {
  const status = options.status ?? "启用";
  const search = options.search?.trim() ?? "";
  return useQuery({
    queryKey: [CATALOG_BRANDS_KEY, status, search],
    queryFn: () => fetchCatalogBrands({ status, search }),
    enabled: options.enabled ?? true,
    staleTime: 30_000,
  });
}

function useInvalidateBrandQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [CATALOG_BRANDS_KEY] });
    qc.invalidateQueries({ queryKey: [LEGACY_BRANDS_KEY] });
  };
}

export function useCreateCatalogBrand() {
  const invalidate = useInvalidateBrandQueries();
  return useMutation({
    mutationFn: (payload: BrandCreatePayload) => createCatalogBrand(payload),
    onSuccess: () => {
      invalidate();
      toast.success("品牌已创建");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateCatalogBrand() {
  const invalidate = useInvalidateBrandQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: BrandUpdatePayload }) =>
      updateCatalogBrand(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("品牌已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteCatalogBrand() {
  const invalidate = useInvalidateBrandQueries();
  return useMutation({
    mutationFn: deleteCatalogBrand,
    onSuccess: () => {
      invalidate();
      toast.success("品牌已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
