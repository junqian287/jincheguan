import { apiClient } from "@/shared/lib/api/client";
import type {
  ColorGroup,
  ColorGroupPayload,
} from "@/features/catalog/color-groups/types/color-group";

const BASE = "/api/v1/color-groups";

export async function fetchColorGroups(filters?: { brand?: string }): Promise<ColorGroup[]> {
  const params: Record<string, string> = {};
  if (filters?.brand?.trim()) params.brand = filters.brand.trim();

  const res = await apiClient.get<ColorGroup[]>(BASE, {
    params: Object.keys(params).length > 0 ? params : undefined,
  });
  return res.data;
}

export async function createColorGroup(payload: ColorGroupPayload): Promise<ColorGroup> {
  const res = await apiClient.post<ColorGroup>(BASE, payload);
  return res.data;
}

export async function updateColorGroup(
  id: string,
  payload: ColorGroupPayload
): Promise<ColorGroup> {
  const res = await apiClient.put<ColorGroup>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function deleteColorGroup(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}
