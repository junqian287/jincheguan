import type { QueryKey } from "@tanstack/react-query";

export const STOCK_OUT_ORDERS_KEY = "stockOutOrders";
export const STOCK_OUT_STATS_KEY = "stockOutStats";
export const STOCK_OUT_META_KEY = "stockOutMeta";
export const STOCK_OUT_DETAIL_KEY = "stockOutDetail";
export const STOCK_OUT_VEHICLE_OPTIONS_KEY = "stockOutVehicleOptions";
export const STOCK_OUT_PRODUCT_OPTIONS_KEY = "stockOutProductOptions";
export const STOCK_OUT_FRAME_OPTIONS_KEY = "stockOutFrameOptions";

type InventoryKeys = {
  vehicles: string;
  stockStats: string;
};

const DEFAULT_INVENTORY_KEYS: InventoryKeys = {
  vehicles: "vehicles",
  stockStats: "stockStats",
};

export function getStockOutInvalidationKeys(
  scope: "draft" | "confirmed",
  inventoryKeys: InventoryKeys = DEFAULT_INVENTORY_KEYS
): QueryKey[] {
  const baseKeys: QueryKey[] = [
    [STOCK_OUT_ORDERS_KEY],
    [STOCK_OUT_STATS_KEY],
    [STOCK_OUT_META_KEY],
    [STOCK_OUT_DETAIL_KEY],
  ];

  if (scope === "draft") {
    return baseKeys;
  }

  return [
    ...baseKeys,
    [STOCK_OUT_VEHICLE_OPTIONS_KEY],
    [STOCK_OUT_PRODUCT_OPTIONS_KEY],
    [STOCK_OUT_FRAME_OPTIONS_KEY],
    [inventoryKeys.vehicles],
    [inventoryKeys.stockStats],
  ];
}
