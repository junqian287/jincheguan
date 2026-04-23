"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, FileDown, Loader2, Printer, Save, X } from "lucide-react";
import { useAuth } from "@/shared/auth";
import { PortalDropdown, type PortalDropdownOption as DropdownOption } from "@/shared/ui";
import { fetchCounterparties } from "@/features/partners/api/counterparties";
import { matchesCounterpartyForBusiness, type SalesBusinessType } from "@/features/sales/lib/business";
import {
  fetchSalesExchangeTargetFrameOptions,
  fetchSalesExchangeTargetProductOptions,
} from "@/features/sales/sales-exchange/api/sales-exchange";
import { fetchStockOutOrders, getStockOutOrder } from "@/features/sales/stock-out/api/stock-out";
import {
  SALES_EXCHANGE_TARGET_FRAME_OPTIONS_KEY,
  SALES_EXCHANGE_TARGET_PRODUCT_OPTIONS_KEY,
  useSalesExchangeTargetVehicleOptions,
} from "@/features/sales/sales-exchange/hooks/useSalesExchangeOrders";
import {
  buildVehicleOptionsFromProducts,
  mergeVehicleOptions,
} from "@/shared/lib/vehicle-option-utils";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { cn, formatPrice } from "@/shared/lib/utils";
import type {
  SalesExchangeMeta,
  SalesExchangeOrderDetail,
  SalesExchangeOrderItemInput,
  SalesExchangeProductOption,
  SalesExchangeVehicleOption,
} from "@/features/sales/sales-exchange/types/sales-exchange";
import type { StockOutOrderDetail, StockOutOrderSummary } from "@/features/sales/stock-out/types/stock-out";

interface DraftRow {
  tempId: string;
  from_sku_id: string;
  from_label: string;
  available_frame_numbers: string[];
  selected_frame_numbers: string[];
  to_vehicle_id: string;
  to_sku_id: string;
  to_label: string;
  selected_to_frame_numbers: string[];
  difference_amount: string;
}

interface FormState {
  exchange_date: string;
  customer_name: string;
  handler_name: string;
  warehouse_name: string;
  remark: string;
  items: DraftRow[];
}

export interface SalesExchangeDialogPayload {
  business_type?: SalesBusinessType;
  exchange_at?: string;
  source_stock_out_order_id?: string;
  source_stock_out_order_no?: string;
  customer_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: SalesExchangeOrderItemInput[];
}

interface SalesExchangeOrderDialogProps {
  open: boolean;
  mode: "create" | "edit" | "view";
  order: SalesExchangeOrderDetail | null;
  meta: SalesExchangeMeta | undefined;
  businessType: SalesBusinessType;
  moduleLabel: string;
  customerLabel: string;
  busy: boolean;
  onClose: () => void;
  onSaveDraft: (payload: SalesExchangeDialogPayload) => Promise<void>;
  onConfirm: (payload: SalesExchangeDialogPayload) => Promise<void>;
  onPrint?: () => void;
  onExport?: () => void;
}

const DEFAULT_HANDLER = "";

function makeRow(overrides?: Partial<DraftRow>): DraftRow {
  return {
    tempId: Math.random().toString(36).slice(2, 10),
    from_sku_id: "",
    from_label: "",
    available_frame_numbers: [],
    selected_frame_numbers: [],
    to_vehicle_id: "",
    to_sku_id: "",
    to_label: "",
    selected_to_frame_numbers: [],
    difference_amount: "",
    ...overrides,
  };
}

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function toExchangeIso(value: string) {
  const now = new Date();
  const date = new Date(`${value}T00:00:00`);
  date.setHours(now.getHours(), now.getMinutes(), now.getSeconds(), now.getMilliseconds());
  return date.toISOString();
}

function parseMoney(value: string) {
  if (!value.trim()) return 0;
  const num = Number(value);
  return Number.isFinite(num) ? num : 0;
}

function rowHasContent(row: DraftRow) {
  return Boolean(row.from_sku_id || row.to_vehicle_id || row.to_sku_id || row.selected_frame_numbers.length > 0);
}

function mapDefaultForm(meta: SalesExchangeMeta | undefined): FormState {
  return {
    exchange_date: todayString(),
    customer_name: "",
    handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(undefined, meta?.warehouses),
    remark: "",
    items: [makeRow()],
  };
}

function mapOrderToForm(order: SalesExchangeOrderDetail | null, meta: SalesExchangeMeta | undefined): FormState {
  if (!order) return mapDefaultForm(meta);
  return {
    exchange_date: order.exchange_at.slice(0, 10),
    customer_name: order.customer_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(order.warehouse_name, meta?.warehouses),
    remark: order.remark ?? "",
    items:
      order.items.length > 0
        ? order.items.map((item) =>
            makeRow({
              from_sku_id: item.from_sku_id,
              from_label: item.from_sku_color
                ? `${item.from_vehicle_name} · ${item.from_sku_color}`
                : item.from_vehicle_name,
              available_frame_numbers: item.frame_numbers,
              selected_frame_numbers: item.frame_numbers,
              to_vehicle_id: item.to_vehicle_id,
              to_sku_id: item.to_sku_id,
              to_label: item.to_sku_color
                ? `${item.to_vehicle_name} · ${item.to_sku_color}`
                : item.to_vehicle_name,
              selected_to_frame_numbers: item.to_frame_numbers ?? [],
              difference_amount: item.difference_amount,
            })
          )
        : [makeRow()],
  };
}

export function SalesExchangeOrderDialog({
  open,
  mode,
  order,
  meta,
  businessType,
  moduleLabel,
  customerLabel,
  busy,
  onClose,
  onSaveDraft,
  onConfirm,
  onPrint,
  onExport,
}: SalesExchangeOrderDialogProps) {
  const { user } = useAuth();
  const currentHandlerName = user?.real_name?.trim() || meta?.handlers[0] || DEFAULT_HANDLER;
  const readonly = mode === "view";
  const [form, setForm] = useState<FormState>(() => mapOrderToForm(order, meta));
  const [validationError, setValidationError] = useState<string | null>(null);
  const [customerQuery, setCustomerQuery] = useState("");
  const [customerDropdownOpen, setCustomerDropdownOpen] = useState(false);
  const [selectedStockOutOrderId, setSelectedStockOutOrderId] = useState<string | null>(null);
  const [targetVehicleQuery, setTargetVehicleQuery] = useState("");
  const [targetVehicleOptionCache, setTargetVehicleOptionCache] = useState<
    Record<string, SalesExchangeVehicleOption>
  >({});
  const customerBoxRef = useRef<HTMLDivElement>(null);
  const deferredCustomerQuery = useDeferredValue(customerQuery);
  const deferredTargetVehicleQuery = useDeferredValue(targetVehicleQuery);

  useEffect(() => {
    if (!open) return;
    setForm(mapOrderToForm(order, meta));
    setValidationError(null);
    setCustomerQuery(order?.customer_name ?? "");
    setCustomerDropdownOpen(false);
    setSelectedStockOutOrderId(order?.source_stock_out_order_id ?? null);
    setTargetVehicleQuery("");
    setTargetVehicleOptionCache({});
  }, [open, order, meta]);

  useEffect(() => {
    if (!open || mode === "view") return;
    setForm((prev) => ({ ...prev, handler_name: currentHandlerName }));
  }, [currentHandlerName, mode, open]);

  useEffect(() => {
    if (!open || readonly) return;
    function handleMouseDown(event: MouseEvent) {
      if (customerBoxRef.current?.contains(event.target as Node)) return;
      setCustomerDropdownOpen(false);
    }
    document.addEventListener("mousedown", handleMouseDown);
    return () => document.removeEventListener("mousedown", handleMouseDown);
  }, [open, readonly]);

  const targetVehicleOptionsQuery = useSalesExchangeTargetVehicleOptions(
    deferredTargetVehicleQuery.trim(),
    open
  );
  const selectedTargetVehicleIds = useMemo(
    () => Array.from(new Set(form.items.map((item) => item.to_vehicle_id).filter(Boolean))),
    [form.items]
  );
  useEffect(() => {
    const fetchedOptions = targetVehicleOptionsQuery.data ?? [];
    if (!open || fetchedOptions.length === 0) return;
    setTargetVehicleOptionCache((prev) => {
      const next = { ...prev };
      for (const item of fetchedOptions) {
        next[item.vehicle_id] = item;
      }
      return next;
    });
  }, [open, targetVehicleOptionsQuery.data]);
  const targetProductOptionQueries = useQueries({
    queries: selectedTargetVehicleIds.map((vehicleId) => ({
      queryKey: [SALES_EXCHANGE_TARGET_PRODUCT_OPTIONS_KEY, vehicleId],
      queryFn: () => fetchSalesExchangeTargetProductOptions(vehicleId),
      enabled: open,
      staleTime: 30_000,
    })),
  });
  const targetProductOptionsByVehicle = useMemo(() => {
    const map: Record<string, SalesExchangeProductOption[]> = {};
    selectedTargetVehicleIds.forEach((vehicleId, index) => {
      map[vehicleId] = targetProductOptionQueries[index]?.data ?? [];
    });
    return map;
  }, [selectedTargetVehicleIds, targetProductOptionQueries]);
  const targetProductLoadingByVehicle = useMemo(() => {
    const map: Record<string, boolean> = {};
    selectedTargetVehicleIds.forEach((vehicleId, index) => {
      map[vehicleId] = Boolean(targetProductOptionQueries[index]?.isLoading);
    });
    return map;
  }, [selectedTargetVehicleIds, targetProductOptionQueries]);
  const targetProducts = useMemo(
    () => Object.values(targetProductOptionsByVehicle).flat(),
    [targetProductOptionsByVehicle]
  );
  const targetVehicleFallbackOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        targetProducts,
        (product): SalesExchangeVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.label,
          brand: product.brand,
          model_name: product.model_name,
        })
      ),
    [targetProducts]
  );
  const targetVehicleOptions = useMemo(
    () =>
      mergeVehicleOptions(
        targetVehicleOptionsQuery.data,
        selectedTargetVehicleIds,
        targetVehicleOptionCache,
        targetVehicleFallbackOptions
      ),
    [
      selectedTargetVehicleIds,
      targetVehicleFallbackOptions,
      targetVehicleOptionCache,
      targetVehicleOptionsQuery.data,
    ]
  );
  const targetVehicleMap = useMemo(
    () =>
      Object.fromEntries(targetVehicleOptions.map((item) => [item.vehicle_id, item])) as Record<
        string,
        SalesExchangeVehicleOption
      >,
    [targetVehicleOptions]
  );
  const targetVehicleDropdownOptions: DropdownOption[] = useMemo(
    () =>
      targetVehicleOptions.map((item) => ({
        value: item.vehicle_id,
        label: item.label,
        searchText: `${item.brand} ${item.model_name}`,
      })),
    [targetVehicleOptions]
  );
  const targetProductMap = useMemo(
    () =>
      Object.fromEntries(targetProducts.map((item) => [item.sku_id, item])) as Record<
        string,
        SalesExchangeProductOption
      >,
    [targetProducts]
  );
  const selectedTargetSkuIds = useMemo(
    () => Array.from(new Set(form.items.map((item) => item.to_sku_id).filter(Boolean))),
    [form.items]
  );
  const targetFrameQueries = useQueries({
    queries: selectedTargetSkuIds.map((skuId) => ({
      queryKey: [SALES_EXCHANGE_TARGET_FRAME_OPTIONS_KEY, skuId],
      queryFn: () => fetchSalesExchangeTargetFrameOptions(skuId),
      enabled: open,
      staleTime: 10_000,
    })),
  });
  const targetFrameNumbersBySku = useMemo(() => {
    const map: Record<string, string[]> = {};
    selectedTargetSkuIds.forEach((skuId, index) => {
      map[skuId] = targetFrameQueries[index]?.data?.available_frame_numbers ?? [];
    });
    return map;
  }, [selectedTargetSkuIds, targetFrameQueries]);

  const customerOrdersQuery = useQuery({
    queryKey: ["salesExchangeCustomerStockOutOrders", businessType, form.customer_name.trim()],
    enabled: open && !readonly && Boolean(form.customer_name.trim()),
    queryFn: async () => {
      const result = await fetchStockOutOrders({
        status: "已出库",
        outbound_type: businessType,
        customer_name: form.customer_name.trim(),
        limit: 50,
      });
      return result.items;
    },
    staleTime: 10_000,
  });
  const selectedStockOutOrderQuery = useQuery({
    queryKey: ["salesExchangeSelectedStockOutOrder", selectedStockOutOrderId],
    enabled: open && !readonly && Boolean(selectedStockOutOrderId),
    queryFn: () => getStockOutOrder(selectedStockOutOrderId as string),
  });
  const customerSearchQuery = useQuery({
    queryKey: ["salesExchangeCounterpartySearch", businessType, deferredCustomerQuery],
    enabled: open && !readonly && customerDropdownOpen && Boolean(deferredCustomerQuery.trim()),
    queryFn: async () => {
      const result = await fetchCounterparties({
        role: "全部",
        status: "启用",
        search: deferredCustomerQuery.trim(),
        limit: 200,
      });
      return result.items.filter((item) => matchesCounterpartyForBusiness(item, businessType));
    },
    staleTime: 10_000,
  });
  const filteredCustomerOptions = (customerSearchQuery.data ?? []).map((item) => ({
    value: item.name,
    label: item.name,
  }));
  const customerOrders = useMemo(
    () =>
      (customerOrdersQuery.data ?? []).filter(
        (item) => !["已退货", "已换货", "已退换"].includes(item.special_status)
      ),
    [customerOrdersQuery.data]
  );

  const buildRowsFromStockOutOrder = useCallback(
    (stockOutOrder: StockOutOrderDetail, currentRows: DraftRow[] = []) => {
      const currentRowsBySku = new Map(currentRows.map((row) => [row.from_sku_id, row]));
      const nextRows = stockOutOrder.items
        .filter((item) => item.frame_numbers.length > 0)
        .map((item) => {
          const currentRow = currentRowsBySku.get(item.sku_id);
          const nextSelectedFrames =
            currentRow?.selected_frame_numbers.filter((frameNumber) =>
              item.frame_numbers.includes(frameNumber)
            ) ?? item.frame_numbers;
          const availableTargetFrames = targetFrameNumbersBySku[currentRow?.to_sku_id ?? ""] ?? [];
          return makeRow({
            from_sku_id: item.sku_id,
            from_label: item.sku_color
              ? `${item.vehicle_name} · ${item.sku_color}`
              : item.vehicle_name,
            available_frame_numbers: item.frame_numbers,
            selected_frame_numbers: nextSelectedFrames,
            to_vehicle_id: currentRow?.to_vehicle_id ?? "",
            to_sku_id: currentRow?.to_sku_id ?? "",
            to_label: currentRow?.to_label ?? "",
            selected_to_frame_numbers:
              currentRow?.selected_to_frame_numbers.filter((frameNumber) =>
                availableTargetFrames.includes(frameNumber)
              ) ?? [],
            difference_amount: currentRow?.difference_amount ?? "",
          });
        });
      return nextRows.length > 0 ? nextRows : [makeRow()];
    },
    [targetFrameNumbersBySku]
  );

  useEffect(() => {
    if (!selectedStockOutOrderQuery.data || readonly) return;
    setForm((prev) => ({
      ...prev,
      items: buildRowsFromStockOutOrder(selectedStockOutOrderQuery.data, prev.items),
    }));
    setValidationError(null);
  }, [buildRowsFromStockOutOrder, readonly, selectedStockOutOrderQuery.data]);

  useEffect(() => {
    if (!open || readonly) return;
    setForm((prev) => {
      let changed = false;
      const nextItems = prev.items.map((row) => {
        if (!row.to_sku_id) return row;
        const allowed = targetFrameNumbersBySku[row.to_sku_id] ?? [];
        const filtered = row.selected_to_frame_numbers.filter((frameNumber) => allowed.includes(frameNumber));
        if (filtered.length === row.selected_to_frame_numbers.length) return row;
        changed = true;
        return {
          ...row,
          selected_to_frame_numbers: filtered,
        };
      });
      return changed ? { ...prev, items: nextItems } : prev;
    });
  }, [open, readonly, targetFrameNumbersBySku]);

  if (!open) return null;

  function updateForm<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function updateRow(tempId: string, updater: (row: DraftRow) => DraftRow) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.tempId === tempId ? updater(row) : row)),
    }));
  }

  function handleSelectStockOutOrder(orderSummary: StockOutOrderSummary) {
    setSelectedStockOutOrderId(orderSummary.id);
    setValidationError(null);
  }

  function handleSelectTargetVehicle(tempId: string, vehicleId: string) {
    updateRow(tempId, (current) => ({
      ...current,
      to_vehicle_id: vehicleId,
      to_sku_id: "",
      to_label: "",
      selected_to_frame_numbers: [],
    }));
  }

  function handleSelectTargetProduct(tempId: string, skuId: string) {
    updateRow(tempId, (current) => ({
      ...current,
      to_sku_id: skuId,
      to_label: targetProductMap[skuId]?.label ?? current.to_label,
      selected_to_frame_numbers: [],
    }));
  }

  function toggleFrameSelection(tempId: string, frameNumber: string) {
    updateRow(tempId, (row) => {
      const exists = row.selected_frame_numbers.includes(frameNumber);
      return {
        ...row,
        selected_frame_numbers: exists
          ? row.selected_frame_numbers.filter((item) => item !== frameNumber)
          : [...row.selected_frame_numbers, frameNumber],
      };
    });
  }

  function toggleTargetFrameSelection(tempId: string, frameNumber: string) {
    updateRow(tempId, (row) => {
      const exists = row.selected_to_frame_numbers.includes(frameNumber);
      return {
        ...row,
        selected_to_frame_numbers: exists
          ? row.selected_to_frame_numbers.filter((item) => item !== frameNumber)
          : [...row.selected_to_frame_numbers, frameNumber],
      };
    });
  }

  function buildPayload(): SalesExchangeDialogPayload {
    const errors: string[] = [];
    if (!form.exchange_date) errors.push("请选择换货日期");
    if (!form.customer_name.trim()) errors.push(`请填写${customerLabel}`);
    if (!readonly && !order && !selectedStockOutOrderId) errors.push("请先选择销售出库单");
    if (!form.handler_name.trim()) errors.push("请填写经办人");

    const items = form.items.filter(rowHasContent).map((row, index) => {
      const quantity = row.selected_frame_numbers.length;
      if (!row.from_sku_id) errors.push(`第 ${index + 1} 行缺少来源商品`);
      if (!row.to_sku_id) errors.push(`第 ${index + 1} 行未选择换入商品`);
      if (row.from_sku_id && row.to_sku_id && row.from_sku_id === row.to_sku_id) {
        errors.push(`第 ${index + 1} 行换出和换入商品不能相同`);
      }
      if (!quantity) errors.push(`第 ${index + 1} 行缺少车架号`);
      if (row.selected_to_frame_numbers.length !== quantity) {
        errors.push(`第 ${index + 1} 行请为换出商品选择 ${quantity} 个序列号`);
      }
      const targetProduct = targetProductMap[row.to_sku_id];
      if (targetProduct && targetProduct.current_stock < quantity) {
        errors.push(`第 ${index + 1} 行换入商品库存不足`);
      }
      return {
        from_sku_id: row.from_sku_id,
        to_sku_id: row.to_sku_id,
        quantity,
        frame_numbers: row.selected_frame_numbers,
        to_frame_numbers: row.selected_to_frame_numbers,
        difference_amount: parseMoney(row.difference_amount),
      };
    });

    if (items.length === 0) errors.push("请至少选择一条换货明细");
    if (errors.length > 0) throw new Error(errors[0]);

    return {
      business_type: businessType,
      exchange_at: toExchangeIso(form.exchange_date),
      source_stock_out_order_id: selectedStockOutOrderId ?? order?.source_stock_out_order_id ?? undefined,
      source_stock_out_order_no:
        customerOrders.find((item) => item.id === selectedStockOutOrderId)?.order_no ??
        order?.source_stock_out_order_no ??
        undefined,
      customer_name: form.customer_name.trim() || undefined,
      handler_name: form.handler_name.trim() || undefined,
      warehouse_name: form.warehouse_name.trim() || undefined,
      remark: form.remark.trim() || undefined,
      items,
    };
  }

  async function handleSaveDraft() {
    try {
      setValidationError(null);
      await onSaveDraft(buildPayload());
      onClose();
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "保存草稿失败");
    }
  }

  async function handleConfirm() {
    try {
      setValidationError(null);
      await onConfirm(buildPayload());
      onClose();
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "确认换货失败");
    }
  }

  const summary = form.items.reduce(
    (acc, row) => {
      const quantity = row.selected_frame_numbers.length;
      const amount = parseMoney(row.difference_amount);
      if (row.from_sku_id && row.to_sku_id && quantity > 0) {
        acc.items += 1;
        acc.quantity += quantity;
        acc.amount += amount;
      }
      return acc;
    },
    { items: 0, quantity: 0, amount: 0 }
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4 py-4">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={onClose} />
      <div className="relative flex h-[88vh] w-full max-w-[1240px] flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
          <h3 className="text-xl font-semibold text-gray-900">
            {mode === "create"
              ? `新建${moduleLabel}换货单`
              : mode === "edit"
                ? `编辑${moduleLabel}换货单`
                : `${moduleLabel}换货单详情`}
          </h3>
          <div className="flex items-center gap-2">
            {readonly && order ? (
              <>
                <button
                  onClick={onExport}
                  className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-3 py-2 text-sm text-gray-700 transition hover:bg-gray-50"
                >
                  <FileDown size={15} />
                  导出明细
                </button>
                <button
                  onClick={onPrint}
                  className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-3 py-2 text-sm text-gray-700 transition hover:bg-gray-50"
                >
                  <Printer size={15} />
                  打印 / PDF
                </button>
              </>
            ) : null}
            <button onClick={onClose} className="flex h-9 w-9 items-center justify-center rounded-full text-gray-400 hover:bg-gray-100 hover:text-gray-600">
              <X size={18} />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-auto px-6 py-4">
          <div className="space-y-2">
            <section className="rounded-xl border border-gray-100 bg-gray-50/70 px-4 py-3">
              <div className="grid grid-cols-1 gap-2 md:grid-cols-[150px_240px_180px_auto] md:items-end">
                <InlineField label="换货日期">
                  <input type="date" value={form.exchange_date} onChange={(e) => updateForm("exchange_date", e.target.value)} className={compactInputClassName()} disabled={readonly} />
                </InlineField>
                <InlineField label={customerLabel}>
                  <div ref={customerBoxRef} className="relative">
                    <input
                      value={customerQuery}
                      onChange={(e) => {
                        const nextCustomer = e.target.value;
                        setCustomerQuery(nextCustomer);
                        setCustomerDropdownOpen(true);
                        setSelectedStockOutOrderId(null);
                        setForm((prev) => ({
                          ...prev,
                          customer_name: nextCustomer === prev.customer_name ? prev.customer_name : "",
                          items: [makeRow()],
                        }));
                        setValidationError(null);
                      }}
                      onFocus={() => setCustomerDropdownOpen(true)}
                      className={compactInputClassName()}
                      disabled={readonly}
                      placeholder={`搜索${customerLabel}`}
                    />
                    {!readonly && customerDropdownOpen ? (
                      <div className="absolute left-0 right-0 top-[calc(100%+4px)] z-20 overflow-hidden rounded-lg border border-gray-200 bg-white shadow-lg">
                        {customerSearchQuery.isLoading ? (
                          <div className="px-3 py-2 text-sm text-gray-400">搜索中...</div>
                        ) : filteredCustomerOptions.length > 0 ? (
                          filteredCustomerOptions.map((option) => (
                            <button
                              key={option.value}
                              type="button"
                              onMouseDown={() => {
                                setCustomerQuery(option.label);
                                setCustomerDropdownOpen(false);
                                setSelectedStockOutOrderId(null);
                                setForm((prev) => ({
                                  ...prev,
                                  customer_name: option.value,
                                  items: [makeRow()],
                                }));
                                setValidationError(null);
                              }}
                              className="block w-full px-3 py-2 text-left text-sm text-gray-700 transition hover:bg-gray-50"
                            >
                              {option.label}
                            </button>
                          ))
                        ) : (
                          <div className="px-3 py-2 text-sm text-gray-400">搜不到{customerLabel}</div>
                        )}
                      </div>
                    ) : null}
                  </div>
                </InlineField>
                <InlineField label="经办人">
                  <input value={form.handler_name} readOnly className={compactInputClassName()} disabled />
                </InlineField>
                <InlineField label="仓库">
                  <PortalDropdown
                    value={form.warehouse_name}
                    onChange={(value) => updateForm("warehouse_name", value)}
                    options={buildWarehouseOptions(meta?.warehouses, form.warehouse_name)}
                    placeholder="选择仓库"
                    className={compactInputClassName()}
                    disabled={readonly}
                    picker={{
                      title: "选择仓库",
                      searchPlaceholder: "搜索仓库",
                      columns: [
                        {
                          key: "warehouse",
                          header: "仓库名称",
                          render: (option) => (
                            <span className="font-medium text-gray-900">{option.label}</span>
                          ),
                        },
                      ],
                    }}
                  />
                </InlineField>
              </div>
            </section>

            {!readonly && form.customer_name.trim() ? (
              <section className="overflow-hidden rounded-2xl border border-gray-100 bg-white">
                <div className="border-b border-gray-100 px-5 py-3">
                  <h4 className="text-base font-semibold text-gray-900">可换货出库单</h4>
                </div>
                <div className="max-h-56 overflow-auto">
                  {customerOrdersQuery.isLoading ? (
                    <div className="flex items-center justify-center py-10 text-gray-400">
                      <Loader2 size={18} className="animate-spin" />
                    </div>
                  ) : customerOrders.length === 0 ? (
                    <div className="px-5 py-10 text-center text-sm text-gray-400">该{customerLabel}暂无可换货的出库单</div>
                  ) : (
                    <table className="w-full min-w-[720px] text-sm">
                      <thead>
                        <tr className="bg-gray-50 text-xs text-gray-500">
                          <th className="px-5 py-3 text-left font-medium">单据编号</th>
                          <th className="px-4 py-3 text-left font-medium">出库时间</th>
                          <th className="px-4 py-3 text-center font-medium">总数量</th>
                          <th className="px-4 py-3 text-right font-medium">总金额</th>
                        </tr>
                      </thead>
                      <tbody>
                        {customerOrders.map((stockOutOrder) => (
                          <tr
                            key={stockOutOrder.id}
                            onClick={() => handleSelectStockOutOrder(stockOutOrder)}
                            className={cn(
                              "cursor-pointer border-t border-gray-100 transition hover:bg-blue-50/50",
                              selectedStockOutOrderId === stockOutOrder.id ? "bg-blue-50" : "bg-white"
                            )}
                          >
                            <td className="px-5 py-4 font-medium text-blue-700">{stockOutOrder.order_no}</td>
                            <td className="px-4 py-4 text-gray-600">{new Date(stockOutOrder.outbound_at).toLocaleString("zh-CN")}</td>
                            <td className="px-4 py-4 text-center text-gray-700">{stockOutOrder.total_quantity}</td>
                            <td className="px-4 py-4 text-right font-medium text-gray-900">¥{formatPrice(stockOutOrder.total_amount)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </section>
            ) : null}

            <section className="flex min-h-[520px] flex-col overflow-hidden rounded-2xl border border-gray-100 bg-white">
              <div className="flex items-center justify-between border-b border-gray-100 px-5 py-3">
                <h4 className="text-base font-semibold text-gray-900">换货商品明细</h4>
              </div>
              <div className="flex-1 overflow-y-auto px-5 py-4">
                {!readonly && ((form.customer_name.trim() && customerOrdersQuery.isLoading) || selectedStockOutOrderQuery.isLoading) ? (
                  <div className="py-16 text-center text-gray-400">
                    <Loader2 size={18} className="mx-auto animate-spin" />
                  </div>
                ) : (
                  <div className="space-y-4">
                    {form.items.map((row, index) => {
                      const targetProduct = targetProductMap[row.to_sku_id];
                      const quantity = row.selected_frame_numbers.length;
                      const differenceAmount = parseMoney(row.difference_amount);
                      const availableTargetFrames = targetFrameNumbersBySku[row.to_sku_id] ?? [];
                      const targetProductsForVehicle = targetProductOptionsByVehicle[row.to_vehicle_id] ?? [];
                      const targetProductDropdownOptions: DropdownOption[] = targetProductsForVehicle.map((item) => ({
                        value: item.sku_id,
                        label: `${item.label} · 库存${item.current_stock}`,
                      }));
                      return (
                        <div key={row.tempId} className="overflow-hidden rounded-2xl border border-gray-200 bg-white">
                          <div className="border-b border-gray-100 bg-gray-50 px-4 py-3">
                            <div className="flex items-center justify-between gap-3">
                              <div>
                                <div className="text-sm font-semibold text-gray-900">第 {index + 1} 项换货</div>
                                <div className="mt-1 text-xs text-gray-500">上面是原销售单绑定信息，下面是本次换出的新商品</div>
                              </div>
                              <div className="rounded-full bg-white px-3 py-1 text-xs font-medium text-gray-600 ring-1 ring-gray-200">
                                已选 {quantity} 台
                              </div>
                            </div>
                          </div>

                          <div className="grid gap-4 border-b border-gray-100 bg-gray-50/60 px-4 py-4 lg:grid-cols-[240px_1fr_110px]">
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">要换出的原商品</div>
                              <div className="flex min-h-11 items-center rounded-xl border border-gray-200 bg-white px-3 text-sm font-medium text-gray-800">
                                {row.from_label || "—"}
                              </div>
                            </div>
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">要换出的车架号</div>
                              <div className="min-h-[64px] rounded-xl border border-gray-200 bg-white p-3">
                                {row.available_frame_numbers.length === 0 ? (
                                  <div className="text-sm text-gray-400">暂无车架号</div>
                                ) : (
                                  <div className="flex flex-wrap gap-2">
                                    {row.available_frame_numbers.map((frameNumber) => {
                                      const checked = row.selected_frame_numbers.includes(frameNumber);
                                      return readonly ? (
                                        checked ? (
                                          <span key={frameNumber} className="rounded-full bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-700 ring-1 ring-blue-200">
                                            {frameNumber}
                                          </span>
                                        ) : null
                                      ) : (
                                        <label
                                          key={frameNumber}
                                          className={cn(
                                            "inline-flex cursor-pointer items-center gap-2 rounded-full px-3 py-1.5 text-xs font-medium ring-1 transition",
                                            checked
                                              ? "bg-blue-50 text-blue-700 ring-blue-200"
                                              : "bg-white text-gray-600 ring-gray-200 hover:bg-gray-50"
                                          )}
                                        >
                                          <input
                                            type="checkbox"
                                            checked={checked}
                                            onChange={() => toggleFrameSelection(row.tempId, frameNumber)}
                                            className="h-3.5 w-3.5 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                                          />
                                          {frameNumber}
                                        </label>
                                      );
                                    })}
                                  </div>
                                )}
                              </div>
                            </div>
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">数量</div>
                              <div className="flex h-11 items-center justify-center rounded-xl border border-gray-200 bg-white text-sm font-semibold text-gray-800">
                                {quantity || "—"}
                              </div>
                            </div>
                          </div>

                          <div className="grid gap-4 px-4 py-4 lg:grid-cols-[280px_1fr_160px_110px]">
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">被换出的新商品</div>
                              {readonly ? (
                                <div className="space-y-2">
                                  <div className="flex min-h-11 items-center rounded-xl border border-gray-200 bg-gray-50 px-3 text-sm font-medium text-gray-800">
                                    {targetVehicleMap[row.to_vehicle_id]?.label ?? "—"}
                                  </div>
                                  <div className="flex min-h-11 items-center rounded-xl border border-gray-200 bg-gray-50 px-3 text-sm font-medium text-gray-800">
                                    {targetProduct?.label ?? (row.to_label || "—")}
                                  </div>
                                </div>
                              ) : (
                                <div className="space-y-2">
                                  <PortalDropdown
                                    value={row.to_vehicle_id}
                                    onChange={(value) => handleSelectTargetVehicle(row.tempId, value)}
                                    options={targetVehicleDropdownOptions}
                                    placeholder="选择换入车型"
                                    className="w-full"
                                    disabled={!selectedStockOutOrderId || targetVehicleOptionsQuery.isLoading}
                                    loading={targetVehicleOptionsQuery.isLoading || targetVehicleOptionsQuery.isFetching}
                                    onOpenChange={(nextOpen) => {
                                      if (!nextOpen) setTargetVehicleQuery("");
                                    }}
                                    onSearchChange={setTargetVehicleQuery}
                                    picker={{
                                      title: "选择换入车型",
                                      searchPlaceholder: "搜索车型或品牌",
                                      loadingText: "车型加载中...",
                                      columns: [
                                        {
                                          key: "model",
                                          header: "车型名称",
                                          render: (option) => (
                                            <span className="font-medium text-gray-900">{option.label}</span>
                                          ),
                                        },
                                        {
                                          key: "brand",
                                          header: "品牌",
                                          render: (option) => targetVehicleMap[option.value]?.brand ?? "—",
                                        },
                                      ],
                                    }}
                                  />
                                  <PortalDropdown
                                    value={row.to_sku_id}
                                    onChange={(value) => handleSelectTargetProduct(row.tempId, value)}
                                    options={targetProductDropdownOptions}
                                    placeholder={
                                      !row.to_vehicle_id
                                        ? "先选车型"
                                        : (targetProductLoadingByVehicle[row.to_vehicle_id] ?? false)
                                          ? "商品加载中"
                                          : "选择换入商品"
                                    }
                                    className="w-full"
                                    disabled={
                                      !selectedStockOutOrderId ||
                                      !row.to_vehicle_id ||
                                      (targetProductLoadingByVehicle[row.to_vehicle_id] ?? false)
                                    }
                                  />
                                </div>
                              )}
                            </div>
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">换出商品序列号</div>
                              <div className="min-h-[64px] rounded-xl border border-gray-200 bg-white p-3">
                                {!row.to_sku_id ? (
                                  <div className="text-sm text-gray-400">先选择换入商品</div>
                                ) : availableTargetFrames.length === 0 ? (
                                  <div className="text-sm text-gray-400">当前无可用序列号</div>
                                ) : (
                                  <div className="flex flex-wrap gap-2">
                                    {availableTargetFrames.map((frameNumber) => {
                                      const checked = (row.selected_to_frame_numbers ?? []).includes(frameNumber);
                                      return readonly ? (
                                        checked ? (
                                          <span key={frameNumber} className="rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200">
                                            {frameNumber}
                                          </span>
                                        ) : null
                                      ) : (
                                        <label
                                          key={frameNumber}
                                          className={cn(
                                            "inline-flex cursor-pointer items-center gap-2 rounded-full px-3 py-1.5 text-xs font-medium ring-1 transition",
                                            checked
                                              ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                                              : "bg-white text-gray-600 ring-gray-200 hover:bg-gray-50"
                                          )}
                                        >
                                          <input
                                            type="checkbox"
                                            checked={checked}
                                            onChange={() => toggleTargetFrameSelection(row.tempId, frameNumber)}
                                            disabled={!checked && (row.selected_to_frame_numbers ?? []).length >= quantity && quantity > 0}
                                            className="h-3.5 w-3.5 rounded border-gray-300 text-emerald-600 focus:ring-emerald-500"
                                          />
                                          {frameNumber}
                                        </label>
                                      );
                                    })}
                                  </div>
                                )}
                              </div>
                            </div>
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">补退差额</div>
                              {readonly ? (
                                <div className="flex h-11 items-center justify-center rounded-xl border border-gray-200 bg-gray-50 px-3 text-sm font-medium text-gray-800">
                                  ¥{formatPrice(differenceAmount)}
                                </div>
                              ) : (
                                <input
                                  value={row.difference_amount}
                                  onChange={(e) => updateRow(row.tempId, (current) => ({ ...current, difference_amount: e.target.value }))}
                                  className={compactInputClassName()}
                                  placeholder="0"
                                />
                              )}
                            </div>
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">当前库存</div>
                              <div className="rounded-xl border border-gray-200 bg-gray-50 px-3 py-2 text-center">
                                <div className="text-sm font-semibold text-gray-900">{targetProduct ? targetProduct.current_stock : "—"}</div>
                                <div className="mt-1 text-xs text-gray-400">{quantity > 0 ? `需选 ${quantity} 个序列号` : ""}</div>
                              </div>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </section>
          </div>
        </div>

        <div className="border-t border-gray-100 bg-white px-6 py-4">
          {validationError ? (
            <div className="mb-4 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">
              <AlertCircle size={16} className="mt-0.5 flex-shrink-0" />
              <span>{validationError}</span>
            </div>
          ) : null}

          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="rounded-2xl bg-gray-50 px-4 py-3 text-sm text-gray-600">
              <div className="flex flex-wrap items-center gap-5">
                <span>明细数：<strong className="text-gray-900">{summary.items}</strong></span>
                <span>总数量：<strong className="text-gray-900">{summary.quantity}</strong></span>
                <span>补退差额：<strong className="text-gray-900">¥{formatPrice(summary.amount)}</strong></span>
              </div>
            </div>
            <div className="flex flex-wrap justify-end gap-3">
              <button onClick={onClose} className="h-11 rounded-xl border border-gray-200 px-5 text-sm font-medium text-gray-700 hover:bg-gray-50">
                {readonly ? "关闭" : "取消"}
              </button>
              {readonly ? null : (
                <>
                  <button onClick={() => void handleSaveDraft()} disabled={busy} className="inline-flex h-11 items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-5 text-sm font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-60">
                    {busy ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
                    保存草稿
                  </button>
                  <button onClick={() => void handleConfirm()} disabled={busy} className="inline-flex h-11 items-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">
                    {busy ? <Loader2 size={15} className="animate-spin" /> : null}
                    确认换货
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function InlineField({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[11px] font-medium text-gray-500">{label}</span>
      {children}
    </div>
  );
}

function compactInputClassName() {
  return "h-9 w-full rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-900 outline-none transition-colors placeholder:text-gray-400 focus:border-blue-400 focus:ring-2 focus:ring-blue-500/20";
}
