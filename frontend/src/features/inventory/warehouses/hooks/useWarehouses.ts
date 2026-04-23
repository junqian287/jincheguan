"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  createWarehouse,
  deleteWarehouse,
  fetchWarehouses,
  updateWarehouse,
} from "@/features/inventory/warehouses/api/warehouses";
import { PURCHASE_EXCHANGE_META_KEY } from "@/features/procurement/purchase-exchange/hooks/usePurchaseExchangeOrders";
import { PURCHASE_RETURN_META_KEY } from "@/features/procurement/purchase-return/hooks/usePurchaseReturnOrders";
import { STOCK_IN_META_KEY } from "@/features/procurement/stock-in/hooks/useStockInOrders";
import { SALES_EXCHANGE_META_KEY } from "@/features/sales/sales-exchange/hooks/useSalesExchangeOrders";
import { SALES_RETURN_META_KEY } from "@/features/sales/sales-return/hooks/useSalesReturnOrders";
import { STOCK_OUT_META_KEY } from "@/features/sales/stock-out/hooks/useStockOutOrders";
import type { WarehousePayload } from "@/features/inventory/warehouses/types/warehouse";

export const WAREHOUSES_KEY = "warehouses";

export function useWarehouses(search?: string, enabled = true) {
  return useQuery({
    queryKey: [WAREHOUSES_KEY, search ?? ""],
    queryFn: () => fetchWarehouses(search),
    enabled,
    staleTime: 30_000,
  });
}

function useInvalidateWarehouseQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [WAREHOUSES_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_IN_META_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_OUT_META_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_META_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_EXCHANGE_META_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_META_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_EXCHANGE_META_KEY] });
  };
}

export function useCreateWarehouse() {
  const invalidate = useInvalidateWarehouseQueries();
  return useMutation({
    mutationFn: (payload: WarehousePayload) => createWarehouse(payload),
    onSuccess: () => {
      invalidate();
      toast.success("仓库已创建");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateWarehouse() {
  const invalidate = useInvalidateWarehouseQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: WarehousePayload }) =>
      updateWarehouse(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("仓库已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteWarehouse() {
  const invalidate = useInvalidateWarehouseQueries();
  return useMutation({
    mutationFn: (id: string) => deleteWarehouse(id),
    onSuccess: () => {
      invalidate();
      toast.success("仓库已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
