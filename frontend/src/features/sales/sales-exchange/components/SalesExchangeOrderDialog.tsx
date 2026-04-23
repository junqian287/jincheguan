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
      <div
        className="absolute inset-0 backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={onClose}
      />
      <div
        className="card-editorial relative flex h-[88vh] w-full max-w-[1240px] flex-col overflow-hidden animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between px-6 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <p className="label-caps mb-1">
              Sales Exchange · {mode === "create" ? "New · 新建" : mode === "edit" ? "Edit · 编辑" : "View · 详情"}
            </p>
            <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              {mode === "create"
                ? `新建${moduleLabel}换货单`
                : mode === "edit"
                  ? `编辑${moduleLabel}换货单`
                  : `${moduleLabel}换货单详情`}
            </h3>
          </div>
          <div className="flex items-center gap-2">
            {readonly && order ? (
              <>
                <button onClick={onExport} className="btn-outline">
                  <FileDown size={14} />
                  导出明细
                </button>
                <button onClick={onPrint} className="btn-outline">
                  <Printer size={14} />
                  打印 / PDF
                </button>
              </>
            ) : null}
            <button
              onClick={onClose}
              className="btn-ghost p-2"
              style={{ color: "var(--color-ink-muted)" }}
              aria-label="关闭"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-auto px-6 py-4">
          <div className="space-y-2">
            <section
              className="px-4 py-3"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-surface-muted)",
              }}
            >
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
                      <div
                        className="absolute left-0 right-0 top-[calc(100%+4px)] z-20 overflow-hidden"
                        style={{
                          borderRadius: "var(--radius-md)",
                          border: "1px solid var(--color-hairline)",
                          backgroundColor: "var(--color-surface)",
                          boxShadow: "var(--shadow-lg)",
                        }}
                      >
                        {customerSearchQuery.isLoading ? (
                          <div className="px-3 py-2 text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                            搜索中...
                          </div>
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
                              className="block w-full px-3 py-2 text-left text-[13px] transition-colors"
                              style={{ color: "var(--color-ink)" }}
                              onMouseEnter={(e) =>
                                (e.currentTarget.style.backgroundColor = "var(--color-surface-muted)")
                              }
                              onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "transparent")}
                            >
                              {option.label}
                            </button>
                          ))
                        ) : (
                          <div className="px-3 py-2 text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                            搜不到{customerLabel}
                          </div>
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
                            <span style={{ color: "var(--color-ink)" }}>{option.label}</span>
                          ),
                        },
                      ],
                    }}
                  />
                </InlineField>
              </div>
            </section>

            {!readonly && form.customer_name.trim() ? (
              <section
                className="overflow-hidden"
                style={{
                  borderRadius: "var(--radius-lg)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface)",
                }}
              >
                <div
                  className="px-5 py-3"
                  style={{ borderBottom: "1px solid var(--color-hairline)" }}
                >
                  <p className="label-caps">可换货出库单</p>
                </div>
                <div className="max-h-56 overflow-auto">
                  {customerOrdersQuery.isLoading ? (
                    <div
                      className="flex items-center justify-center py-10"
                      style={{ color: "var(--color-ink-faint)" }}
                    >
                      <Loader2 size={16} className="animate-spin" />
                    </div>
                  ) : customerOrders.length === 0 ? (
                    <div
                      className="px-5 py-10 text-center text-[12.5px]"
                      style={{ color: "var(--color-ink-faint)" }}
                    >
                      该{customerLabel}暂无可换货的出库单
                    </div>
                  ) : (
                    <table className="w-full min-w-[720px] text-[13px]">
                      <thead>
                        <tr style={{ backgroundColor: "var(--color-surface-muted)" }}>
                          <th className="px-5 py-3 text-left label-caps">单据编号</th>
                          <th className="px-4 py-3 text-left label-caps">出库时间</th>
                          <th className="px-4 py-3 text-center label-caps">总数量</th>
                          <th className="px-4 py-3 text-right label-caps">总金额</th>
                        </tr>
                      </thead>
                      <tbody>
                        {customerOrders.map((stockOutOrder) => {
                          const isSelected = selectedStockOutOrderId === stockOutOrder.id;
                          return (
                            <tr
                              key={stockOutOrder.id}
                              onClick={() => handleSelectStockOutOrder(stockOutOrder)}
                              className="cursor-pointer transition-colors"
                              style={{
                                borderTop: "1px solid var(--color-hairline)",
                                backgroundColor: isSelected ? "var(--color-accent-wash)" : "transparent",
                              }}
                              onMouseEnter={(e) => {
                                if (!isSelected) {
                                  e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                                }
                              }}
                              onMouseLeave={(e) => {
                                if (!isSelected) {
                                  e.currentTarget.style.backgroundColor = "transparent";
                                }
                              }}
                            >
                              <td className="px-5 py-3 font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                                {stockOutOrder.order_no}
                              </td>
                              <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
                                {new Date(stockOutOrder.outbound_at).toLocaleString("zh-CN")}
                              </td>
                              <td
                                className="px-4 py-3 text-center font-mono tabular-nums"
                                style={{ color: "var(--color-ink)" }}
                              >
                                {stockOutOrder.total_quantity}
                              </td>
                              <td
                                className="px-4 py-3 text-right font-mono tabular-nums"
                                style={{ color: "var(--color-ink)" }}
                              >
                                ¥{formatPrice(stockOutOrder.total_amount)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  )}
                </div>
              </section>
            ) : null}

            <section
              className="flex min-h-[520px] flex-col overflow-hidden"
              style={{
                borderRadius: "var(--radius-lg)",
                border: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-surface)",
              }}
            >
              <div
                className="flex items-center justify-between px-5 py-3"
                style={{ borderBottom: "1px solid var(--color-hairline)" }}
              >
                <p className="label-caps">换货商品明细</p>
              </div>
              <div className="flex-1 overflow-y-auto px-5 py-4">
                {!readonly && ((form.customer_name.trim() && customerOrdersQuery.isLoading) || selectedStockOutOrderQuery.isLoading) ? (
                  <div className="py-16 text-center" style={{ color: "var(--color-ink-faint)" }}>
                    <Loader2 size={16} className="mx-auto animate-spin" />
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
                        <div
                          key={row.tempId}
                          className="overflow-hidden"
                          style={{
                            borderRadius: "var(--radius-lg)",
                            border: "1px solid var(--color-hairline)",
                            backgroundColor: "var(--color-surface)",
                          }}
                        >
                          <div
                            className="px-4 py-3"
                            style={{
                              borderBottom: "1px solid var(--color-hairline)",
                              backgroundColor: "var(--color-surface-muted)",
                            }}
                          >
                            <div className="flex items-center justify-between gap-3">
                              <div>
                                <p className="label-caps">第 {index + 1} 项换货</p>
                                <div
                                  className="mt-1 text-[12px]"
                                  style={{ color: "var(--color-ink-muted)" }}
                                >
                                  上面是原销售单绑定信息，下面是本次换出的新商品
                                </div>
                              </div>
                              <span className="pill font-mono tabular-nums">已选 {quantity} 台</span>
                            </div>
                          </div>

                          <div
                            className="grid gap-4 px-4 py-4 lg:grid-cols-[240px_1fr_110px]"
                            style={{
                              borderBottom: "1px solid var(--color-hairline)",
                              backgroundColor: "var(--color-surface-muted)",
                            }}
                          >
                            <div>
                              <p className="label-caps mb-2">要换出的原商品</p>
                              <div
                                className="flex min-h-9 items-center px-3 text-[13px]"
                                style={{
                                  borderRadius: "var(--radius-md)",
                                  border: "1px solid var(--color-hairline)",
                                  backgroundColor: "var(--color-surface)",
                                  color: "var(--color-ink)",
                                }}
                              >
                                {row.from_label || "—"}
                              </div>
                            </div>
                            <div>
                              <p className="label-caps mb-2">要换出的车架号</p>
                              <div
                                className="min-h-[64px] p-3"
                                style={{
                                  borderRadius: "var(--radius-md)",
                                  border: "1px solid var(--color-hairline)",
                                  backgroundColor: "var(--color-surface)",
                                }}
                              >
                                {row.available_frame_numbers.length === 0 ? (
                                  <div className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                                    暂无车架号
                                  </div>
                                ) : (
                                  <div className="flex flex-wrap gap-2">
                                    {row.available_frame_numbers.map((frameNumber) => {
                                      const checked = row.selected_frame_numbers.includes(frameNumber);
                                      return readonly ? (
                                        checked ? (
                                          <span
                                            key={frameNumber}
                                            className="pill pill-accent font-mono tabular-nums"
                                          >
                                            {frameNumber}
                                          </span>
                                        ) : null
                                      ) : (
                                        <label
                                          key={frameNumber}
                                          className="inline-flex cursor-pointer items-center gap-2 px-3 py-1.5 text-[12px] font-mono tabular-nums transition-colors"
                                          style={{
                                            borderRadius: "var(--radius-full)",
                                            border: `1px solid ${checked ? "var(--color-accent)" : "var(--color-hairline)"}`,
                                            backgroundColor: checked ? "var(--color-accent-wash)" : "var(--color-surface)",
                                            color: checked ? "var(--color-accent)" : "var(--color-ink-muted)",
                                          }}
                                        >
                                          <input
                                            type="checkbox"
                                            checked={checked}
                                            onChange={() => toggleFrameSelection(row.tempId, frameNumber)}
                                            className="h-3.5 w-3.5"
                                            style={{ accentColor: "var(--color-ink)" }}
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
                              <p className="label-caps mb-2">数量</p>
                              <div
                                className="flex h-9 items-center justify-center text-[13px] font-mono tabular-nums"
                                style={{
                                  borderRadius: "var(--radius-md)",
                                  border: "1px solid var(--color-hairline)",
                                  backgroundColor: "var(--color-surface)",
                                  color: "var(--color-ink)",
                                }}
                              >
                                {quantity || "—"}
                              </div>
                            </div>
                          </div>

                          <div className="grid gap-4 px-4 py-4 lg:grid-cols-[280px_1fr_160px_110px]">
                            <div>
                              <p className="label-caps mb-2">被换出的新商品</p>
                              {readonly ? (
                                <div className="space-y-2">
                                  <div
                                    className="flex min-h-9 items-center px-3 text-[13px]"
                                    style={{
                                      borderRadius: "var(--radius-md)",
                                      border: "1px solid var(--color-hairline)",
                                      backgroundColor: "var(--color-surface-muted)",
                                      color: "var(--color-ink)",
                                    }}
                                  >
                                    {targetVehicleMap[row.to_vehicle_id]?.label ?? "—"}
                                  </div>
                                  <div
                                    className="flex min-h-9 items-center px-3 text-[13px]"
                                    style={{
                                      borderRadius: "var(--radius-md)",
                                      border: "1px solid var(--color-hairline)",
                                      backgroundColor: "var(--color-surface-muted)",
                                      color: "var(--color-ink)",
                                    }}
                                  >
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
                                            <span style={{ color: "var(--color-ink)" }}>{option.label}</span>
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
                              <p className="label-caps mb-2">换出商品序列号</p>
                              <div
                                className="min-h-[64px] p-3"
                                style={{
                                  borderRadius: "var(--radius-md)",
                                  border: "1px solid var(--color-hairline)",
                                  backgroundColor: "var(--color-surface)",
                                }}
                              >
                                {!row.to_sku_id ? (
                                  <div className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                                    先选择换入商品
                                  </div>
                                ) : availableTargetFrames.length === 0 ? (
                                  <div className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                                    当前无可用序列号
                                  </div>
                                ) : (
                                  <div className="flex flex-wrap gap-2">
                                    {availableTargetFrames.map((frameNumber) => {
                                      const checked = (row.selected_to_frame_numbers ?? []).includes(frameNumber);
                                      return readonly ? (
                                        checked ? (
                                          <span
                                            key={frameNumber}
                                            className="pill pill-success font-mono tabular-nums"
                                          >
                                            {frameNumber}
                                          </span>
                                        ) : null
                                      ) : (
                                        <label
                                          key={frameNumber}
                                          className="inline-flex cursor-pointer items-center gap-2 px-3 py-1.5 text-[12px] font-mono tabular-nums transition-colors"
                                          style={{
                                            borderRadius: "var(--radius-full)",
                                            border: `1px solid ${checked ? "var(--color-success)" : "var(--color-hairline)"}`,
                                            backgroundColor: checked ? "var(--color-success-wash)" : "var(--color-surface)",
                                            color: checked ? "var(--color-success)" : "var(--color-ink-muted)",
                                          }}
                                        >
                                          <input
                                            type="checkbox"
                                            checked={checked}
                                            onChange={() => toggleTargetFrameSelection(row.tempId, frameNumber)}
                                            disabled={!checked && (row.selected_to_frame_numbers ?? []).length >= quantity && quantity > 0}
                                            className="h-3.5 w-3.5"
                                            style={{ accentColor: "var(--color-success)" }}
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
                              <p className="label-caps mb-2">补退差额</p>
                              {readonly ? (
                                <div
                                  className="flex h-9 items-center justify-center px-3 text-[13px] font-mono tabular-nums"
                                  style={{
                                    borderRadius: "var(--radius-md)",
                                    border: "1px solid var(--color-hairline)",
                                    backgroundColor: "var(--color-surface-muted)",
                                    color: "var(--color-ink)",
                                  }}
                                >
                                  ¥{formatPrice(differenceAmount)}
                                </div>
                              ) : (
                                <div className="relative">
                                  <span
                                    className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[12.5px]"
                                    style={{ color: "var(--color-ink-faint)" }}
                                  >
                                    ¥
                                  </span>
                                  <input
                                    value={row.difference_amount}
                                    onChange={(e) => updateRow(row.tempId, (current) => ({ ...current, difference_amount: e.target.value }))}
                                    className={cn(compactInputClassName(), "pl-7 text-center font-mono tabular-nums")}
                                    placeholder="0"
                                  />
                                </div>
                              )}
                            </div>
                            <div>
                              <p className="label-caps mb-2">当前库存</p>
                              <div
                                className="px-3 py-2 text-center"
                                style={{
                                  borderRadius: "var(--radius-md)",
                                  border: "1px solid var(--color-hairline)",
                                  backgroundColor: "var(--color-surface-muted)",
                                }}
                              >
                                <div
                                  className="font-display tabular-nums"
                                  style={{ fontSize: "16px", color: "var(--color-ink)" }}
                                >
                                  {targetProduct ? targetProduct.current_stock : "—"}
                                </div>
                                <div
                                  className="mt-1 text-[11.5px] font-mono tabular-nums"
                                  style={{ color: "var(--color-ink-faint)" }}
                                >
                                  {quantity > 0 ? `需选 ${quantity} 个序列号` : ""}
                                </div>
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

        <div
          className="px-6 py-4"
          style={{
            borderTop: "1px solid var(--color-hairline)",
            backgroundColor: "var(--color-surface-muted)",
          }}
        >
          {validationError ? (
            <div
              className="mb-4 flex items-start gap-2 px-4 py-3 text-[12.5px]"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px solid var(--color-danger)",
                backgroundColor: "var(--color-danger-wash)",
                color: "var(--color-danger)",
              }}
            >
              <AlertCircle size={14} className="mt-0.5 flex-shrink-0" />
              <span>{validationError}</span>
            </div>
          ) : null}

          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div
              className="px-4 py-3"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-surface)",
              }}
            >
              <div className="flex flex-wrap items-center gap-5 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
                <span className="flex items-center gap-1.5">
                  <span className="label-caps">明细数</span>
                  <strong className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                    {summary.items}
                  </strong>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="label-caps">总数量</span>
                  <strong className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                    {summary.quantity}
                  </strong>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="label-caps">补退差额</span>
                  <strong className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                    ¥{formatPrice(summary.amount)}
                  </strong>
                </span>
              </div>
            </div>
            <div className="flex flex-wrap justify-end gap-3">
              <button onClick={onClose} className="btn-outline">
                {readonly ? "关闭" : "取消"}
              </button>
              {readonly ? null : (
                <>
                  <button
                    onClick={() => void handleSaveDraft()}
                    disabled={busy}
                    className="btn-outline disabled:opacity-60"
                  >
                    {busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                    保存草稿
                  </button>
                  <button
                    onClick={() => void handleConfirm()}
                    disabled={busy}
                    className="btn-ink disabled:opacity-60"
                  >
                    {busy ? <Loader2 size={14} className="animate-spin" /> : null}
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
    <div className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}

function compactInputClassName() {
  return "input-ink w-full h-9 px-3";
}
