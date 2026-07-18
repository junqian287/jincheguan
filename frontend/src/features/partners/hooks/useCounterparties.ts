"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  createCounterparty,
  deleteCounterparty,
  fetchCounterparties,
  updateCounterparty,
} from "@/features/partners/api/counterparties";
import type {
  CounterpartyFilters,
  CounterpartyPayload,
} from "@/features/partners/types/counterparty";
import { PURCHASE_EXCHANGE_META_KEY } from "@/features/procurement/purchase-exchange/hooks/usePurchaseExchangeOrders";
import { PURCHASE_ORDER_META_KEY } from "@/features/procurement/purchase-order/hooks/usePurchaseOrders";
import { PURCHASE_RETURN_META_KEY } from "@/features/procurement/purchase-return/hooks/usePurchaseReturnOrders";
import { STOCK_IN_META_KEY } from "@/features/procurement/stock-in/hooks/useStockInOrders";
import { SALES_RETURN_META_KEY } from "@/features/sales/sales-return/hooks/useSalesReturnOrders";
import { STOCK_OUT_META_KEY } from "@/features/sales/stock-out/hooks/useStockOutOrders";

export const COUNTERPARTIES_KEY = "counterparties";

export function useCounterparties(filters: Partial<CounterpartyFilters>, enabled = true) {
  return useQuery({
    queryKey: [COUNTERPARTIES_KEY, filters],
    queryFn: () => fetchCounterparties(filters),
    enabled,
  });
}

function useInvalidateCounterpartyQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [COUNTERPARTIES_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_IN_META_KEY] });
    qc.invalidateQueries({ queryKey: [STOCK_OUT_META_KEY] });
    qc.invalidateQueries({ queryKey: [SALES_RETURN_META_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_RETURN_META_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_EXCHANGE_META_KEY] });
    qc.invalidateQueries({ queryKey: [PURCHASE_ORDER_META_KEY] });
  };
}

export function useCreateCounterparty() {
  const invalidate = useInvalidateCounterpartyQueries();
  return useMutation({
    mutationFn: (payload: CounterpartyPayload) => createCounterparty(payload),
    onSuccess: () => {
      invalidate();
      toast.success("往来对象已新增");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateCounterparty() {
  const invalidate = useInvalidateCounterpartyQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<CounterpartyPayload> }) =>
      updateCounterparty(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("往来对象已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useDeleteCounterparty() {
  const invalidate = useInvalidateCounterpartyQueries();
  return useMutation({
    mutationFn: deleteCounterparty,
    onSuccess: () => {
      invalidate();
      toast.success("往来对象已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
