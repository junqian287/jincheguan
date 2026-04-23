"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  fetchNavigationItems,
  updateNavigationItems,
} from "@/shared/layout/api/navigation";
import type { NavigationItem } from "@/shared/layout/types/navigation";

export const NAVIGATION_ITEMS_KEY = "navigationItems";

export function useNavigationItems() {
  return useQuery({
    queryKey: [NAVIGATION_ITEMS_KEY],
    queryFn: fetchNavigationItems,
    staleTime: 60_000,
  });
}

export function useUpdateNavigationItems() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (items: Array<Pick<NavigationItem, "key" | "sort_order">>) =>
      updateNavigationItems(items),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [NAVIGATION_ITEMS_KEY] });
      toast.success("导航顺序已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
