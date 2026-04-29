"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  createColorGroup,
  deleteColorGroup,
  fetchColorGroups,
  updateColorGroup,
} from "@/features/catalog/color-groups/api/color-groups";
import type { ColorGroupPayload } from "@/features/catalog/color-groups/types/color-group";

export const COLOR_GROUPS_KEY = "colorGroups";

export function useColorGroups(options: { brand?: string; enabled?: boolean } = {}) {
  const brand = options.brand?.trim() || undefined;
  const enabled = options.enabled ?? true;

  return useQuery({
    queryKey: [COLOR_GROUPS_KEY, brand ?? "all"],
    queryFn: () => fetchColorGroups({ brand }),
    enabled,
    staleTime: 30_000,
  });
}

export function useCreateColorGroup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: ColorGroupPayload) => createColorGroup(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [COLOR_GROUPS_KEY] });
      toast.success("颜色组已创建");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateColorGroup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ColorGroupPayload }) =>
      updateColorGroup(id, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [COLOR_GROUPS_KEY] });
      toast.success("颜色组已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteColorGroup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteColorGroup(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [COLOR_GROUPS_KEY] });
      toast.success("颜色组已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
