"use client";

import { useQueries } from "@tanstack/react-query";
import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { AlertCircle, FileDown, Loader2, Plus, Printer, Save, Trash2, X } from "lucide-react";
import { useAuth } from "@/shared/auth";
import { PortalDropdown, type PortalDropdownOption as DropdownOption } from "@/shared/ui";
import { fetchPurchaseReturnProductOptions } from "@/features/procurement/purchase-return/api/purchase-return";
import {
  PURCHASE_RETURN_PRODUCT_OPTIONS_KEY,
  usePurchaseReturnVehicleOptions,
} from "@/features/procurement/purchase-return/hooks/usePurchaseReturnOrders";
import {
  buildVehicleOptionsFromProducts,
  mergeVehicleOptions,
} from "@/shared/lib/vehicle-option-utils";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { cn, formatPrice } from "@/shared/lib/utils";
import type {
  PurchaseReturnMeta,
  PurchaseReturnOrderDetail,
  PurchaseReturnOrderItemInput,
  PurchaseReturnProductOption,
  PurchaseReturnVehicleOption,
} from "@/features/procurement/purchase-return/types/purchase-return";

interface DraftRow {
  tempId: string;
  vehicle_id: string;
  selected_color: string;
  sku_id: string;
  quantity: string;
  unit_cost: string;
  frame_numbers_text: string;
}

interface FormState {
  return_date: string;
  supplier_name: string;
  handler_name: string;
  warehouse_name: string;
  remark: string;
  items: DraftRow[];
}

export interface PurchaseReturnDialogPayload {
  return_at?: string;
  supplier_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: PurchaseReturnOrderItemInput[];
}

interface PurchaseReturnOrderDialogProps {
  open: boolean;
  mode: "create" | "edit" | "view";
  order: PurchaseReturnOrderDetail | null;
  meta: PurchaseReturnMeta | undefined;
  busy: boolean;
  onClose: () => void;
  onSaveDraft: (payload: PurchaseReturnDialogPayload) => Promise<void>;
  onConfirm: (payload: PurchaseReturnDialogPayload) => Promise<void>;
  onPrint?: () => void;
  onExport?: () => void;
}

const DEFAULT_HANDLER = "";

function makeRow(overrides?: Partial<DraftRow>): DraftRow {
  return {
    tempId: Math.random().toString(36).slice(2, 10),
    vehicle_id: "",
    selected_color: "",
    sku_id: "",
    quantity: "",
    unit_cost: "",
    frame_numbers_text: "",
    ...overrides,
  };
}

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function toReturnIso(value: string) {
  const now = new Date();
  const date = new Date(`${value}T00:00:00`);
  date.setHours(now.getHours(), now.getMinutes(), now.getSeconds(), now.getMilliseconds());
  return date.toISOString();
}

function parseMoney(value: string) {
  if (!value.trim()) return undefined;
  const num = Number(value);
  return Number.isFinite(num) ? num : undefined;
}

function parseFrameNumbers(value: string) {
  return value
    .split(/[\s,，]+/)
    .map((item) => item.trim())
    .filter(Boolean)
    .map((item) => item.toUpperCase());
}

function parseQuantity(value: string) {
  const num = Number(value);
  return Number.isInteger(num) && num > 0 ? num : null;
}

function normalizeFrameNumbersInput(value: string) {
  return value
    .toUpperCase()
    .replace(/\s+/g, ",")
    .replace(/[^A-Z0-9,，]/g, "")
    .replace(/，+/g, ",")
    .replace(/,+/g, ",")
    .replace(/^,|,$/g, "");
}

function rowHasContent(row: DraftRow) {
  return Boolean(
    row.vehicle_id || row.selected_color || row.sku_id || row.quantity || row.unit_cost || row.frame_numbers_text.trim()
  );
}

function mapDefaultForm(meta: PurchaseReturnMeta | undefined): FormState {
  return {
    return_date: todayString(),
    supplier_name: "",
    handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(undefined, meta?.warehouses),
    remark: "",
    items: [makeRow()],
  };
}

function mapOrderToForm(order: PurchaseReturnOrderDetail | null, meta: PurchaseReturnMeta | undefined): FormState {
  if (!order) return mapDefaultForm(meta);
  return {
    return_date: order.return_at.slice(0, 10),
    supplier_name: order.supplier_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(order.warehouse_name, meta?.warehouses),
    remark: order.remark ?? "",
    items:
      order.items.length > 0
        ? order.items.map((item) =>
            makeRow({
              vehicle_id: item.vehicle_id,
              selected_color: item.sku_color ?? "",
              sku_id: item.sku_id,
              quantity: String(item.quantity),
              unit_cost: item.unit_cost,
              frame_numbers_text: item.frame_numbers.join(","),
            })
          )
        : [makeRow()],
  };
}

export function PurchaseReturnOrderDialog({
  open,
  mode,
  order,
  meta,
  busy,
  onClose,
  onSaveDraft,
  onConfirm,
  onPrint,
  onExport,
}: PurchaseReturnOrderDialogProps) {
  const { user } = useAuth();
  const currentHandlerName = user?.real_name?.trim() || meta?.handlers[0] || DEFAULT_HANDLER;
  const [form, setForm] = useState<FormState>(() => mapOrderToForm(order, meta));
  const [validationError, setValidationError] = useState<string | null>(null);
  const [vehicleQuery, setVehicleQuery] = useState("");
  const [vehicleOptionCache, setVehicleOptionCache] = useState<
    Record<string, PurchaseReturnVehicleOption>
  >({});
  const readonly = mode === "view";
  const deferredVehicleQuery = useDeferredValue(vehicleQuery);

  useEffect(() => {
    if (!open) return;
    setForm(mapOrderToForm(order, meta));
    setValidationError(null);
    setVehicleQuery("");
    setVehicleOptionCache({});
  }, [open, order, meta]);

  useEffect(() => {
    if (!open || mode === "view") return;
    setForm((prev) => ({ ...prev, handler_name: currentHandlerName }));
  }, [currentHandlerName, mode, open]);

  const selectedVehicleIds = useMemo(
    () => Array.from(new Set(form.items.map((item) => item.vehicle_id).filter(Boolean))),
    [form.items]
  );
  const vehicleOptionsQuery = usePurchaseReturnVehicleOptions(deferredVehicleQuery.trim(), open);
  useEffect(() => {
    const fetchedOptions = vehicleOptionsQuery.data ?? [];
    if (!open || fetchedOptions.length === 0) return;
    setVehicleOptionCache((prev) => {
      const next = { ...prev };
      for (const item of fetchedOptions) {
        next[item.vehicle_id] = item;
      }
      return next;
    });
  }, [open, vehicleOptionsQuery.data]);
  const productOptionQueries = useQueries({
    queries: selectedVehicleIds.map((vehicleId) => ({
      queryKey: [PURCHASE_RETURN_PRODUCT_OPTIONS_KEY, vehicleId],
      queryFn: () => fetchPurchaseReturnProductOptions(vehicleId),
      enabled: open,
      staleTime: 30_000,
    })),
  });
  const productOptionsByVehicle = useMemo(() => {
    const map: Record<string, PurchaseReturnProductOption[]> = {};
    selectedVehicleIds.forEach((vehicleId, index) => {
      map[vehicleId] = productOptionQueries[index]?.data ?? [];
    });
    return map;
  }, [productOptionQueries, selectedVehicleIds]);
  const productLoadingByVehicle = useMemo(() => {
    const map: Record<string, boolean> = {};
    selectedVehicleIds.forEach((vehicleId, index) => {
      map[vehicleId] = Boolean(productOptionQueries[index]?.isLoading);
    });
    return map;
  }, [productOptionQueries, selectedVehicleIds]);
  const products = useMemo(
    () => Object.values(productOptionsByVehicle).flat(),
    [productOptionsByVehicle]
  );
  const selectedVehicleFallbackOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        products,
        (product): PurchaseReturnVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.label,
          brand: product.brand,
          model_name: product.model_name,
          vehicle_category: product.vehicle_category,
          vehicle_type: product.vehicle_type,
          battery_spec: product.battery_spec,
          default_unit_cost: product.default_unit_cost,
        })
      ),
    [products]
  );
  const metaVehicleOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        meta?.product_options,
        (product): PurchaseReturnVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.label,
          brand: product.brand,
          model_name: product.model_name,
          vehicle_category: product.vehicle_category,
          vehicle_type: product.vehicle_type,
          battery_spec: product.battery_spec,
          default_unit_cost: product.default_unit_cost,
        })
      ),
    [meta?.product_options]
  );
  const vehicleOptions = useMemo(
    () =>
      mergeVehicleOptions(
        vehicleOptionsQuery.data,
        selectedVehicleIds,
        vehicleOptionCache,
        [...selectedVehicleFallbackOptions, ...metaVehicleOptions]
      ),
    [
      metaVehicleOptions,
      selectedVehicleFallbackOptions,
      selectedVehicleIds,
      vehicleOptionCache,
      vehicleOptionsQuery.data,
    ]
  );
  const vehicleMap = useMemo(
    () =>
      Object.fromEntries(vehicleOptions.map((item) => [item.vehicle_id, item])) as Record<
        string,
        PurchaseReturnVehicleOption
      >,
    [vehicleOptions]
  );
  const productMap = useMemo(
    () => Object.fromEntries(products.map((item) => [item.sku_id, item])) as Record<string, PurchaseReturnProductOption>,
    [products]
  );

  useEffect(() => {
    if (!open || readonly) return;
    setForm((prev) => {
      let changed = false;
      const nextItems = prev.items.map((row) => {
        if (!row.vehicle_id || row.sku_id) return row;
        const skuOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
        if (skuOptions.length === 0) return row;
        const colorOptions = skuOptions.filter((item) => item.color);
        const noColorSku = skuOptions.find((item) => !item.color);
        if (colorOptions.length > 0 || !noColorSku) return row;
        changed = true;
        return {
          ...row,
          selected_color: noColorSku.color ?? "",
          sku_id: noColorSku.sku_id,
          unit_cost: row.unit_cost || !noColorSku.default_unit_cost ? row.unit_cost : noColorSku.default_unit_cost,
        };
      });
      return changed ? { ...prev, items: nextItems } : prev;
    });
  }, [open, productOptionsByVehicle, readonly]);

  const supplierOptions = (meta?.suppliers ?? []).map((supplier) => ({
    value: supplier,
    label: supplier,
  }));
  const warehouseOptions = buildWarehouseOptions(meta?.warehouses, form.warehouse_name);
  const vehicleSelectOptions: DropdownOption[] = vehicleOptions.map((item) => ({
    value: item.vehicle_id,
    label: item.label,
    searchText: `${item.brand} ${item.model_name} ${item.vehicle_category} ${item.vehicle_type ?? ""} ${item.battery_spec ?? ""}`,
  }));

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

  function handleSelectVehicle(tempId: string, vehicleId: string) {
    const vehicle = vehicleMap[vehicleId];
    if (!vehicle) return;
    const skuOptions = productOptionsByVehicle[vehicleId] ?? [];
    const colorOptions = skuOptions.filter((item) => item.color);
    const noColorSku = skuOptions.find((item) => !item.color);
    updateRow(tempId, (row) => ({
      ...row,
      vehicle_id: vehicleId,
      selected_color: colorOptions.length > 0 ? "" : noColorSku?.color ?? "",
      sku_id: colorOptions.length > 0 ? "" : noColorSku?.sku_id ?? "",
      unit_cost: row.unit_cost || !vehicle.default_unit_cost ? row.unit_cost : vehicle.default_unit_cost,
    }));
  }

  function handleSelectColor(tempId: string, color: string) {
    updateRow(tempId, (row) => {
      const matchedSku = (productOptionsByVehicle[row.vehicle_id] ?? []).find(
        (item) => (item.color ?? "") === color
      );
      return {
        ...row,
        selected_color: color,
        sku_id: matchedSku?.sku_id ?? "",
        unit_cost: row.unit_cost || !matchedSku?.default_unit_cost ? row.unit_cost : matchedSku.default_unit_cost,
      };
    });
  }

  function addRow() {
    setForm((prev) => ({ ...prev, items: [...prev.items, makeRow()] }));
  }

  function removeRow(tempId: string) {
    setForm((prev) => {
      const nextRows = prev.items.filter((row) => row.tempId !== tempId);
      return { ...prev, items: nextRows.length > 0 ? nextRows : [makeRow()] };
    });
  }

  function buildPayload(): PurchaseReturnDialogPayload {
    const errors: string[] = [];
    const cleanedRows = form.items.filter(rowHasContent);
    if (!form.return_date) errors.push("请选择退货日期");
    if (!form.supplier_name.trim()) errors.push("请填写供应商");
    if (!form.handler_name.trim()) errors.push("请填写经办人");
    if (cleanedRows.length === 0) errors.push("请至少添加一条商品明细");

    const items: PurchaseReturnOrderItemInput[] = cleanedRows.map((row, index) => {
      const skuOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
      if (!row.vehicle_id) errors.push(`第 ${index + 1} 行未选择车型`);
      if (skuOptions.some((item) => item.color) && !row.sku_id) {
        errors.push(`第 ${index + 1} 行未选择颜色`);
      }
      if (!row.sku_id) errors.push(`第 ${index + 1} 行商品选择不完整`);
      const quantity = parseQuantity(row.quantity) ?? parseFrameNumbers(row.frame_numbers_text).length;
      if (!Number.isInteger(quantity) || quantity <= 0) errors.push(`第 ${index + 1} 行请填写退货数量`);
      const unitCost = parseMoney(row.unit_cost);
      if (row.unit_cost.trim() && (unitCost === undefined || unitCost < 0)) errors.push(`第 ${index + 1} 行单价格式不正确`);
      const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
      if (frameNumbers.length > quantity) errors.push(`第 ${index + 1} 行车架号数量不能超过退货数量`);
      return {
        sku_id: row.sku_id,
        quantity,
        unit_cost: unitCost,
        frame_numbers: frameNumbers,
      };
    });

    if (errors.length > 0) throw new Error(errors[0]);

    return {
      return_at: toReturnIso(form.return_date),
      supplier_name: form.supplier_name.trim() || undefined,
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
      setValidationError(error instanceof Error ? error.message : "确认退货失败");
    }
  }

  const summary = form.items.reduce(
    (acc, row) => {
      const quantity = parseQuantity(row.quantity) ?? parseFrameNumbers(row.frame_numbers_text).length;
      const unitCost = parseMoney(row.unit_cost) ?? 0;
      if (row.sku_id && Number.isInteger(quantity) && quantity > 0) {
        acc.vehicleTypes += 1;
        acc.quantity += quantity;
        acc.amount += quantity * unitCost;
      }
      return acc;
    },
    { vehicleTypes: 0, quantity: 0, amount: 0 }
  );

  const modeLabel = mode === "create" ? "New · 新建" : mode === "edit" ? "Edit · 编辑" : "View · 详情";
  const titleText = mode === "create" ? "新建采购退货单" : mode === "edit" ? "编辑采购退货单" : "采购退货单详情";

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
            <p className="label-caps mb-1">Purchase Return · {modeLabel}</p>
            <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              {titleText}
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
                <InlineField label="退货日期">
                  <input type="date" value={form.return_date} onChange={(e) => updateForm("return_date", e.target.value)} className={compactInputClassName()} disabled={readonly} />
                </InlineField>
                <InlineField label="供应商">
                  <PortalDropdown
                    value={form.supplier_name}
                    onChange={(value) => updateForm("supplier_name", value)}
                    options={supplierOptions}
                    placeholder="选择供应商"
                    className={compactInputClassName()}
                    disabled={readonly}
                    picker={{
                      title: "选择供应商",
                      searchPlaceholder: "搜索供应商",
                      columns: [
                        {
                          key: "supplier",
                          header: "供应商",
                          render: (option) => (
                            <span className="font-medium text-[var(--color-ink)]">{option.label}</span>
                          ),
                        },
                      ],
                    }}
                  />
                </InlineField>
                <InlineField label="经办人">
                  <input value={form.handler_name} readOnly className={compactInputClassName()} disabled />
                </InlineField>
                <InlineField label="仓库">
                  <PortalDropdown
                    value={form.warehouse_name}
                    onChange={(value) => updateForm("warehouse_name", value)}
                    options={warehouseOptions}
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
                            <span className="font-medium text-[var(--color-ink)]">{option.label}</span>
                          ),
                        },
                      ],
                    }}
                  />
                </InlineField>
              </div>
            </section>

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
                <div>
                  <p className="label-caps mb-0.5">Items · 退货商品明细</p>
                </div>
                <button onClick={addRow} disabled={readonly} className="btn-outline disabled:opacity-50">
                  <Plus size={14} />
                  添加商品
                </button>
              </div>

              <div className="flex-1 overflow-x-auto overflow-y-auto">
                <table className="w-full min-w-[980px] table-fixed text-[13px]">
                  <thead>
                    <tr style={{ backgroundColor: "var(--color-surface-muted)" }}>
                      <th className="label-caps w-[28%] px-5 py-3 text-left">商品信息</th>
                      <th className="label-caps w-[10%] px-4 py-3 text-center">颜色</th>
                      <th className="label-caps w-[18%] px-4 py-3 text-left">车架号</th>
                      <th className="label-caps w-[10%] px-4 py-3 text-center">当前库存</th>
                      <th className="label-caps w-[10%] px-4 py-3 text-center">数量</th>
                      <th className="label-caps w-[11%] px-4 py-3 text-center">单价</th>
                      <th className="label-caps w-[11%] px-4 py-3 text-center">小计</th>
                      <th className="label-caps w-[6%] px-4 py-3 text-center">操作</th>
                    </tr>
                  </thead>
                <tbody>
                  {form.items.map((row) => {
                    const skuOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
                    const productOptionsLoading = productLoadingByVehicle[row.vehicle_id] ?? false;
                    const product = row.sku_id ? productMap[row.sku_id] : undefined;
                    const colorOptions = skuOptions.filter((item) => item.color);
                    const colorSelectOptions: DropdownOption[] = colorOptions.map((item) => ({
                      value: item.color ?? "",
                      label: item.color ?? "",
                      }));
                      const colorValue = product?.color ?? row.selected_color ?? "";
                      const quantity = parseQuantity(row.quantity) ?? parseFrameNumbers(row.frame_numbers_text).length;
                      const unitCost = parseMoney(row.unit_cost) ?? 0;
                      const lineTotal = Number.isInteger(quantity) && quantity > 0 ? quantity * unitCost : 0;
                      return (
                        <tr
                          key={row.tempId}
                          className="transition-colors"
                          style={{ borderTop: "1px solid var(--color-hairline)" }}
                          onMouseEnter={(e) => (e.currentTarget.style.backgroundColor = "var(--color-surface-muted)")}
                          onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "transparent")}
                        >
                          <td className="px-5 py-4">
                            <div>
                              <PortalDropdown
                                value={row.vehicle_id}
                                onChange={(value) => handleSelectVehicle(row.tempId, value)}
                                options={vehicleSelectOptions}
                                placeholder="选择车型"
                                className="w-full max-w-[320px]"
                                disabled={readonly || vehicleOptionsQuery.isLoading}
                                loading={vehicleOptionsQuery.isLoading || vehicleOptionsQuery.isFetching}
                                onOpenChange={(nextOpen) => {
                                  if (!nextOpen) setVehicleQuery("");
                                }}
                                onSearchChange={setVehicleQuery}
                                picker={{
                                  title: "选择车型",
                                  searchPlaceholder: "搜索车型、品牌、车辆大类或车型分类",
                                  loadingText: "车型加载中...",
                                  columns: [
                                    {
                                      key: "model",
                                      header: "车型名称",
                                      render: (option) => (
                                        <span className="font-medium text-[var(--color-ink)]">{option.label}</span>
                                      ),
                                    },
                                    {
                                      key: "brand",
                                      header: "品牌",
                                      render: (option) => vehicleMap[option.value]?.brand ?? "—",
                                    },
                                    {
                                      key: "category",
                                      header: "车辆大类",
                                      render: (option) => vehicleMap[option.value]?.vehicle_category ?? "—",
                                    },
                                    {
                                      key: "type",
                                      header: "车型分类",
                                      render: (option) => vehicleMap[option.value]?.vehicle_type ?? "—",
                                    },
                                  ],
                                }}
                              />
                            </div>
                          </td>
                          <td className="px-4 py-4 align-top">
                            <div className="flex min-h-11 items-center justify-center">
                              <PortalDropdown
                                value={colorValue}
                                onChange={(value) => handleSelectColor(row.tempId, value)}
                                options={colorSelectOptions}
                                placeholder={
                                  !row.vehicle_id
                                    ? "先选车型"
                                    : productOptionsLoading
                                      ? "颜色加载中"
                                      : colorOptions.length > 0
                                        ? "选择颜色"
                                        : "无颜色"
                                }
                                className="w-full max-w-[140px]"
                                disabled={
                                  readonly ||
                                  !row.vehicle_id ||
                                  productOptionsLoading ||
                                  colorOptions.length === 0
                                }
                              />
                            </div>
                          </td>
                          <td className="px-4 py-4 align-top">
                            <input
                              type="text"
                              value={row.frame_numbers_text}
                              onChange={(e) =>
                                updateRow(row.tempId, (current) => ({
                                  ...current,
                                  frame_numbers_text: normalizeFrameNumbersInput(e.target.value),
                                }))
                              }
                              className={inputClassName()}
                              placeholder="多个车架号用逗号分隔"
                              readOnly={readonly}
                            />
                          </td>
                          <td className="px-4 py-4 text-center align-top">
                            <span className="pill font-mono tabular-nums">
                              {product ? `${product.current_stock} 台` : "—"}
                            </span>
                          </td>
                          <td className="px-4 py-4 align-top">
                            <input
                              type="text"
                              inputMode="numeric"
                              value={row.quantity}
                              onChange={(e) =>
                                updateRow(row.tempId, (current) => ({
                                  ...current,
                                  quantity: e.target.value.replace(/\D/g, ""),
                                }))
                              }
                              className={cn(inputClassName(), "text-center font-medium")}
                              placeholder="数量"
                              readOnly={readonly}
                            />
                          </td>
                          <td className="px-4 py-4 align-top">
                            <div className="relative">
                              <span
                                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[13px] font-mono"
                                style={{ color: "var(--color-ink-faint)" }}
                              >
                                ¥
                              </span>
                              <input
                                type="text"
                                inputMode="decimal"
                                value={row.unit_cost}
                                onChange={(e) =>
                                  updateRow(row.tempId, (current) => ({
                                    ...current,
                                    unit_cost: e.target.value.replace(/[^\d.]/g, ""),
                                  }))
                                }
                                className={cn(inputClassName(), "pl-7 text-center font-mono tabular-nums")}
                                readOnly={readonly}
                              />
                            </div>
                          </td>
                          <td className="px-4 py-4 text-center align-top">
                            <div
                              className="font-display tabular-nums"
                              style={{ fontSize: "16px", color: "var(--color-ink)" }}
                            >
                              ¥{formatPrice(lineTotal)}
                            </div>
                            <div
                              className="mt-1 text-[11.5px] font-mono tabular-nums"
                              style={{ color: "var(--color-ink-faint)" }}
                            >
                              {quantity > 0 ? `${quantity}台 × ${formatPrice(unitCost)}元` : "待计算"}
                            </div>
                          </td>
                          <td className="px-4 py-4 text-center align-top">
                            <button
                              onClick={() => removeRow(row.tempId)}
                              disabled={readonly}
                              className="btn-ghost p-2 disabled:cursor-not-allowed disabled:opacity-40"
                              style={{ color: "var(--color-danger)" }}
                            >
                              <Trash2 size={15} />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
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
            <div className="flex flex-wrap items-center gap-5 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
              <span className="label-caps">Totals</span>
              <span>
                车型数：
                <strong className="ml-1 font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                  {summary.vehicleTypes}
                </strong>
              </span>
              <span>
                总数量：
                <strong className="ml-1 font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                  {summary.quantity}
                </strong>
              </span>
              <span>
                合计金额：
                <strong className="ml-1 font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                  ¥{formatPrice(summary.amount)}
                </strong>
              </span>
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
                    确认退货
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
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}

function inputClassName() {
  return "input-ink w-full";
}

function compactInputClassName() {
  return "input-ink w-full h-9 px-3";
}
