import { apiClient } from "@/shared/lib/api/client";
import type {
  Brand,
  BrandCreatePayload,
  BrandStatusFilter,
  BrandUpdatePayload,
} from "@/features/catalog/brands/types/brand";

const BASE = "/api/v1/brands";

export async function fetchCatalogBrands(filters?: {
  status?: BrandStatusFilter;
  search?: string;
}): Promise<Brand[]> {
  const params: Record<string, string> = {};
  if (filters?.status) params.status = filters.status;
  if (filters?.search?.trim()) params.search = filters.search.trim();

  const res = await apiClient.get<Brand[]>(BASE, {
    params: Object.keys(params).length > 0 ? params : undefined,
  });
  return res.data;
}

export async function createCatalogBrand(payload: BrandCreatePayload): Promise<Brand> {
  const res = await apiClient.post<Brand>(BASE, payload);
  return res.data;
}

export async function updateCatalogBrand(
  id: string,
  payload: BrandUpdatePayload
): Promise<Brand> {
  const res = await apiClient.put<Brand>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function deleteCatalogBrand(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}
