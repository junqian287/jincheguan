import { apiClient } from "@/shared/lib/api/client";
import type { NavigationItem } from "@/shared/layout/types/navigation";

const BASE = "/api/v1/navigation-items";

export async function fetchNavigationItems(): Promise<NavigationItem[]> {
  const res = await apiClient.get<NavigationItem[]>(BASE);
  return res.data;
}

export async function updateNavigationItems(
  items: Array<Pick<NavigationItem, "key" | "sort_order">>
): Promise<NavigationItem[]> {
  const res = await apiClient.put<NavigationItem[]>(BASE, items);
  return res.data;
}
