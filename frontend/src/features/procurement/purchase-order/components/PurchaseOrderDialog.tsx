"use client";

import { useQueries } from "@tanstack/react-query";
import { Fragment, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, FileDown, Loader2, Plus, Printer, Save, Trash2 } from "lucide-react";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import {
  OrderDialogBody,
  OrderDialogField,
  OrderDialogFooter,
  OrderDialogHeader,
  OrderDialogInfoSection,
  OrderDialogSection,
  OrderDialogShell,
  OrderDialogSummary,
  PortalDropdown,
  type OrderDialogPresentation,
  type PortalDropdownOption as DropdownOption,
} from "@/shared/ui";
import { SupplierQuickCreateDialog } from "@/features/partners";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { fetchPurchaseOrderProductOptions } from "@/features/procurement/purchase-order/api/purchase-order";
import {
  PURCHASE_ORDER_PRODUCT_OPTIONS_KEY,
  usePurchaseOrderVehicleOptions,
} from "@/features/procurement/purchase-order/hooks/usePurchaseOrders";
import {
  buildVehicleOptionsFromProducts,
  mergeVehicleOptions,
} from "@/shared/lib/vehicle-option-utils";
import { useBrands } from "@/features/catalog/inventory/hooks/useVehicles";
import { applyCurrentHandlerName } from "@/shared/orders/handlerName";
import { cn } from "@/shared/lib/utils";
import { getProductVariantLabel } from "@/features/procurement/lib/product-presentation";
import type {
  PurchaseOrderDetail,
  PurchaseOrderItemInput,
  PurchaseOrderMeta,
  PurchaseOrderProductOption,
  PurchaseOrderProductType,
  PurchaseOrderVehicleOption,
} from "@/features/procurement/purchase-order/types/purchase-order";

interface DraftRow {
  tempId: string;
  product_type: PurchaseOrderProductType | "";
  selected_brand: string;
  vehicle_id: string;
  selected_color: string;
  sku_id: string;
  quantity: string;
  unit_cost: string;
  line_total: string;
  remark: string;
}

interface FormState {
  ordered_date: string;
  supplier_name: string;
  handler_name: string;
  remark: string;
  payable_total: string;
  items: DraftRow[];
}

export interface PurchaseOrderDialogPayload {
  ordered_at?: string;
  supplier_name?: string;
  handler_name?: string;
  remark?: string;
  total_amount?: number;
  items: PurchaseOrderItemInput[];
}

interface PurchaseOrderDialogProps {
  open: boolean;
  mode: "create" | "edit" | "view";
  order: PurchaseOrderDetail | null;
  meta: PurchaseOrderMeta | undefined;
  busy: boolean;
  presentation?: OrderDialogPresentation;
  onReset?: () => void;
  onClose: () => void;
  onSaveDraft: (payload: PurchaseOrderDialogPayload) => Promise<void>;
  onConfirm: (payload: PurchaseOrderDialogPayload) => Promise<void>;
  onPrint?: () => void;
  onExport?: () => void;
}

const DEFAULT_HANDLER = "";

function makeRow(overrides?: Partial<DraftRow>): DraftRow {
  return {
    tempId: Math.random().toString(36).slice(2, 10),
    product_type: "",
    selected_brand: "",
    vehicle_id: "",
    selected_color: "",
    sku_id: "",
    quantity: "",
    unit_cost: "",
    line_total: "",
    remark: "",
    ...overrides,
  };
}

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function toOrderedIso(value: string) {
  const now = new Date();
  const date = new Date(`${value}T00:00:00`);
  date.setHours(now.getHours(), now.getMinutes(), now.getSeconds(), now.getMilliseconds());
  return date.toISOString();
}

function normalizeTextInput(value: string | number | null | undefined) {
  if (value === null || value === undefined) return "";
  return String(value);
}

function parseMoney(value: string | number | null | undefined) {
  const normalized = normalizeTextInput(value);
  if (!normalized.trim()) return undefined;
  const num = Number(normalized);
  return Number.isFinite(num) ? num : undefined;
}

function parseQuantity(value: string) {
  const num = Number(value);
  return Number.isInteger(num) && num > 0 ? num : null;
}

function findProduct(options: PurchaseOrderProductOption[] | undefined, skuId: string) {
  return options?.find((item) => item.sku_id === skuId) ?? null;
}

function getComputedLineTotal(row: Pick<DraftRow, "quantity" | "unit_cost">) {
  const quantity = parseQuantity(row.quantity) ?? 0;
  const unitCost = parseMoney(row.unit_cost) ?? 0;
  return quantity > 0 ? quantity * unitCost : 0;
}

function rowHasContent(row: DraftRow) {
  return Boolean(
    row.vehicle_id ||
      row.selected_color ||
      row.sku_id ||
      row.quantity ||
      row.unit_cost ||
      row.line_total ||
      row.remark.trim()
  );
}

function mapDefaultForm(meta: PurchaseOrderMeta | undefined): FormState {
  return {
    ordered_date: todayString(),
    supplier_name: "",
    handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
    remark: "",
    payable_total: "",
    items: [makeRow()],
  };
}

function mapOrderToForm(order: PurchaseOrderDetail | null, meta: PurchaseOrderMeta | undefined): FormState {
  if (!order) return mapDefaultForm(meta);
  return {
    ordered_date: order.ordered_at.slice(0, 10),
    supplier_name: order.supplier_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    remark: order.remark ?? "",
    payable_total: normalizeTextInput(order.total_amount),
    items:
      order.items.length > 0
        ? order.items.map((item) =>
            makeRow({
              product_type: item.product_type,
              selected_brand: item.brand,
              vehicle_id: item.vehicle_id,
              selected_color: item.sku_color ?? "",
              sku_id: item.sku_id,
              quantity: String(item.quantity),
              unit_cost: normalizeTextInput(item.unit_cost),
              line_total: normalizeTextInput(item.line_total),
              remark: item.remark ?? "",
            })
          )
        : [makeRow()],
  };
}

export function PurchaseOrderDialog({
  open,
  mode,
  order,
  meta,
  busy,
  presentation = "dialog",
  onReset,
  onClose,
  onSaveDraft,
  onConfirm,
  onPrint,
  onExport,
}: PurchaseOrderDialogProps) {
  const { user } = useAuth();
  const currentHandlerName = user?.real_name?.trim() || meta?.handlers[0] || DEFAULT_HANDLER;
  const readonly = mode === "view";
  const isPageMode = presentation === "page";
  const handleReset = onReset ?? onClose;
  const currentHandlerNameRef = useRef(currentHandlerName);
  const [form, setForm] = useState<FormState>(() =>
    applyCurrentHandlerName(mapOrderToForm(order, meta), currentHandlerName, readonly)
  );
  const [validationError, setValidationError] = useState<string | null>(null);
  const [supplierCreateOpen, setSupplierCreateOpen] = useState(false);
  const [supplierCreateInitialName, setSupplierCreateInitialName] = useState("");
  const [vehicleQuery, setVehicleQuery] = useState("");
  const [vehiclePickerBrand, setVehiclePickerBrand] = useState("");
  const [vehicleOptionCache, setVehicleOptionCache] = useState<
    Record<string, PurchaseOrderVehicleOption>
  >({});
  const canCreateSupplier = hasPermission(user, "counterparties.manage");
  const deferredVehicleQuery = useDeferredValue(vehicleQuery);
  const vehicleSearchTerm = deferredVehicleQuery.trim() || vehiclePickerBrand.trim();
  const { data: brands = [] } = useBrands("全部");

  useEffect(() => {
    currentHandlerNameRef.current = currentHandlerName;
  }, [currentHandlerName]);

  useEffect(() => {
    if (!open) return;
    setForm(
      applyCurrentHandlerName(
        mapOrderToForm(order, meta),
        currentHandlerNameRef.current,
        readonly
      )
    );
    setValidationError(null);
    setVehicleQuery("");
    setVehiclePickerBrand("");
    setVehicleOptionCache({});
  }, [open, order, meta, readonly]);

  useEffect(() => {
    if (!open || readonly) return;
    setForm((prev) => applyCurrentHandlerName(prev, currentHandlerName, readonly));
  }, [currentHandlerName, open, readonly]);

  const selectedVehicleIds = useMemo(
    () => Array.from(new Set(form.items.map((item) => item.vehicle_id).filter(Boolean))),
    [form.items]
  );
  const vehicleOptionsQuery = usePurchaseOrderVehicleOptions(vehicleSearchTerm, open);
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
      queryKey: [PURCHASE_ORDER_PRODUCT_OPTIONS_KEY, vehicleId],
      queryFn: () => fetchPurchaseOrderProductOptions(vehicleId),
      enabled: open,
      staleTime: 30_000,
    })),
  });
  const productOptionsByVehicle = useMemo(() => {
    const map: Record<string, PurchaseOrderProductOption[]> = {};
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
  const selectedVehicleFallbackOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        Object.values(productOptionsByVehicle).flat(),
        (product): PurchaseOrderVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.model_name,
          brand: product.brand,
          model_name: product.model_name,
          product_type: product.product_type,
          requires_frame_tracking: product.requires_frame_tracking,
          vehicle_category: product.vehicle_category,
          vehicle_type: product.vehicle_type,
          battery_spec: product.battery_spec,
          compatible_model: product.compatible_model,
          default_unit_cost: product.default_unit_cost,
        })
      ),
    [productOptionsByVehicle]
  );
  const metaVehicleOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        meta?.product_options,
        (product): PurchaseOrderVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.model_name,
          brand: product.brand,
          model_name: product.model_name,
          product_type: product.product_type,
          requires_frame_tracking: product.requires_frame_tracking,
          vehicle_category: product.vehicle_category,
          vehicle_type: product.vehicle_type,
          battery_spec: product.battery_spec,
          compatible_model: product.compatible_model,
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
        PurchaseOrderVehicleOption
      >,
    [vehicleOptions]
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
        return syncAutoLineTotal(row, {
          selected_color: noColorSku.color ?? "",
          sku_id: noColorSku.sku_id,
          unit_cost: row.unit_cost || !noColorSku.default_unit_cost ? row.unit_cost : noColorSku.default_unit_cost,
        });
      });
      return changed ? { ...prev, items: nextItems } : prev;
    });
  }, [open, productOptionsByVehicle, readonly]);

  useEffect(() => {
    if (!open) return undefined;

    return setAssistantPageContextOverride({
      resource_type: order?.id ? "purchase_order" : "purchase_order_form",
      resource_id: order?.id ?? null,
      filters: {
        order_id: order?.id ?? null,
        order_no: order?.order_no ?? null,
        supplier_name: form.supplier_name.trim() || null,
        handler_name: form.handler_name.trim() || null,
        remark: form.remark.trim() || null,
        purchase_order_form_items: form.items
          .map((row) => {
            const product = row.sku_id ? findProduct(productOptionsByVehicle[row.vehicle_id], row.sku_id) : null;
            const vehicle = row.vehicle_id ? vehicleMap[row.vehicle_id] ?? null : null;
            return {
              sku_id: row.sku_id || null,
              product_type: row.product_type || null,
              product_query: product?.model_name ?? vehicle?.model_name ?? null,
              color: row.selected_color || product?.color || null,
              quantity: parseQuantity(row.quantity),
              unit_cost: parseMoney(row.unit_cost) ?? null,
              remark: row.remark.trim() || null,
            };
          })
          .filter((item) => item.sku_id || item.product_query),
      },
    });
  }, [form, open, order?.id, order?.order_no, productOptionsByVehicle, vehicleMap]);

  const brandOptions = useMemo(
    () =>
      Array.from(
        new Set([
          ...brands,
          ...form.items.map((item) => item.selected_brand).filter(Boolean),
        ])
      )
        .sort((left, right) => left.localeCompare(right, "zh-CN"))
        .map((brand) => ({ value: brand, label: brand })),
    [brands, form.items]
  );
  const supplierOptions = useMemo(
    () => (meta?.suppliers ?? []).map((supplier) => ({ value: supplier, label: supplier })),
    [meta?.suppliers]
  );
  const vehicleSelectOptions: DropdownOption[] = useMemo(
    () =>
      vehicleOptions.map((item) => ({
        value: item.vehicle_id,
        label: item.label,
        searchText: `${item.product_type} ${item.brand} ${item.model_name} ${item.vehicle_category} ${item.vehicle_type ?? ""} ${item.battery_spec ?? ""} ${item.compatible_model ?? ""}`,
      })),
    [vehicleOptions]
  );

  if (!open) return null;

  function updateForm<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleOpenSupplierCreate(searchInput: string) {
    setSupplierCreateInitialName(searchInput.trim());
    setSupplierCreateOpen(true);
  }

  function handleSupplierCreated(supplierName: string) {
    updateForm("supplier_name", supplierName);
  }

  function updateRow(tempId: string, updater: (row: DraftRow) => DraftRow) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.tempId === tempId ? updater(row) : row)),
    }));
  }

  function syncAutoLineTotal(row: DraftRow, next: Partial<DraftRow>): DraftRow {
    const merged = { ...row, ...next };
    const currentAmount = parseMoney(row.line_total);
    const previousComputed = getComputedLineTotal(row);
    const shouldSync = !normalizeTextInput(row.line_total).trim() || currentAmount === previousComputed;
    if (!shouldSync) return merged;
    const nextComputed = getComputedLineTotal(merged);
    return {
      ...merged,
      line_total: nextComputed > 0 ? String(nextComputed) : "",
    };
  }

  function handleSelectVehicle(tempId: string, vehicleId: string) {
    const vehicle = vehicleMap[vehicleId];
    if (!vehicle) return;
    const skuOptions = productOptionsByVehicle[vehicleId] ?? [];
    const colorOptions = skuOptions.filter((item) => item.color);
    const noColorSku = skuOptions.find((item) => !item.color);
    updateRow(tempId, (row) =>
      syncAutoLineTotal(row, {
        product_type: vehicle.product_type,
        selected_brand: vehicle.brand,
        vehicle_id: vehicleId,
        selected_color: colorOptions.length > 0 ? "" : noColorSku?.color ?? "",
        sku_id: colorOptions.length > 0 ? "" : noColorSku?.sku_id ?? "",
        unit_cost: row.unit_cost || !vehicle.default_unit_cost ? row.unit_cost : vehicle.default_unit_cost,
      })
    );
  }

  function handleSelectProductType(tempId: string, productType: string) {
    updateRow(tempId, (row) => ({
      ...row,
      product_type: productType as PurchaseOrderProductType,
      selected_brand: "",
      vehicle_id: "",
      selected_color: "",
      sku_id: "",
      unit_cost: "",
      line_total: "",
    }));
  }

  function handleSelectBrand(tempId: string, brand: string) {
    updateRow(tempId, (row) => ({
      ...row,
      selected_brand: brand,
      vehicle_id: "",
      selected_color: "",
      sku_id: "",
      quantity: "",
      unit_cost: "",
      line_total: "",
    }));
  }

  function handleSelectColor(tempId: string, color: string) {
    updateRow(tempId, (row) => {
      const matchedSku = (productOptionsByVehicle[row.vehicle_id] ?? []).find(
        (item) => (item.color ?? "") === color
      );
      return syncAutoLineTotal(row, {
        selected_color: color,
        sku_id: matchedSku?.sku_id ?? "",
        unit_cost: row.unit_cost || !matchedSku?.default_unit_cost ? row.unit_cost : matchedSku.default_unit_cost,
      });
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

  function buildPayload(): PurchaseOrderDialogPayload {
    const errors: string[] = [];
    const cleanedRows = form.items.filter(rowHasContent);
    if (!form.ordered_date) errors.push("请选择下单日期");
    if (!form.supplier_name.trim()) errors.push("请填写供应商");
    if (!form.handler_name.trim()) errors.push("请填写经办人");
    if (cleanedRows.length === 0) errors.push("请至少添加一条商品明细");

    const items: PurchaseOrderItemInput[] = cleanedRows.map((row, index) => {
      const skuOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
      if (!row.product_type) errors.push(`第 ${index + 1} 行未选择商品类型`);
      if (!row.vehicle_id) errors.push(`第 ${index + 1} 行未选择商品`);
      if (skuOptions.some((item) => item.color) && !row.sku_id) {
        errors.push(`第 ${index + 1} 行未选择规格/款式`);
      }
      if (!row.sku_id) errors.push(`第 ${index + 1} 行商品选择不完整`);
      const quantity = parseQuantity(row.quantity);
      if (!quantity) errors.push(`第 ${index + 1} 行请填写订购数量`);
      const unitCost = parseMoney(row.unit_cost);
      if (normalizeTextInput(row.unit_cost).trim() && (unitCost === undefined || unitCost < 0)) {
        errors.push(`第 ${index + 1} 行进价格式不正确`);
      }
      const lineTotal = parseMoney(row.line_total);
      if (normalizeTextInput(row.line_total).trim() && (lineTotal === undefined || lineTotal < 0)) {
        errors.push(`第 ${index + 1} 行金额格式不正确`);
      }
      return {
        sku_id: row.sku_id,
        quantity: quantity ?? 0,
        unit_cost: unitCost,
        line_total: lineTotal,
        remark: row.remark.trim() || undefined,
      };
    });

    if (errors.length > 0) throw new Error(errors[0]);

    const totalAmount = parseMoney(form.payable_total);
    if (normalizeTextInput(form.payable_total).trim() && (totalAmount === undefined || totalAmount < 0)) {
      throw new Error("应付总金额格式不正确");
    }

    return {
      ordered_at: toOrderedIso(form.ordered_date),
      supplier_name: form.supplier_name.trim() || undefined,
      handler_name: form.handler_name.trim() || undefined,
      remark: form.remark.trim() || undefined,
      total_amount: totalAmount,
      items,
    };
  }

  async function handleSaveDraft() {
    try {
      setValidationError(null);
      await onSaveDraft(buildPayload());
      if (!isPageMode) onClose();
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "保存草稿失败");
    }
  }

  async function handleConfirm() {
    try {
      setValidationError(null);
      await onConfirm(buildPayload());
      if (!isPageMode) onClose();
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "确认下单失败");
    }
  }

  const titleText = mode === "create" ? "采购下单" : mode === "edit" ? "编辑采购单" : "采购单详情";
  const resetLabel = readonly ? "关闭" : isPageMode ? (mode === "edit" ? "放弃填写" : "清空") : "取消";

  return (
    <>
    <OrderDialogShell presentation={presentation}>
        <OrderDialogHeader
          title={titleText}
          onClose={onClose}
          showClose={!isPageMode}
          actions={
            readonly && order ? (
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
            ) : null
          }
        />

        <OrderDialogBody>
          <OrderDialogInfoSection>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-[150px_240px_180px_220px] md:items-end">
            <OrderDialogField label="下单日期">
              <input
                type="date"
                value={form.ordered_date}
                onChange={(e) => updateForm("ordered_date", e.target.value)}
                disabled={readonly}
                className={inputClassName}
              />
            </OrderDialogField>
            <OrderDialogField label="供应商">
              <PortalDropdown
                value={form.supplier_name}
                onChange={(value) => updateForm("supplier_name", value)}
                options={supplierOptions}
                placeholder="选择供应商"
                disabled={readonly}
                className={inputClassName}
                picker={{
                  title: "选择供应商",
                  searchPlaceholder: "搜索供应商",
                  action:
                    canCreateSupplier && !readonly
                      ? {
                          label: "新增供货商",
                          onClick: ({ searchInput }) => handleOpenSupplierCreate(searchInput),
                        }
                      : undefined,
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
            </OrderDialogField>
            <OrderDialogField label="经办人">
              <input
                value={form.handler_name}
                readOnly
                disabled
                className={inputClassName}
              />
            </OrderDialogField>
            <OrderDialogField label="备注">
              <input
                value={form.remark}
                onChange={(e) => updateForm("remark", e.target.value)}
                disabled={readonly}
                placeholder="填写采购备注，可选"
                className={inputClassName}
              />
            </OrderDialogField>
          </div>
          </OrderDialogInfoSection>

          <OrderDialogSection title="下单明细">
            <div className="min-h-full overflow-x-auto">
              <table className="order-line-table w-full min-w-[1080px] table-fixed text-sm">
                <colgroup>
                  <col className="w-[8%]" />
                  <col className="w-[12%]" />
                  <col className="w-[22%]" />
                  <col className="w-[10%]" />
                  <col className="w-[9%]" />
                  <col className="w-[10%]" />
                  <col className="w-[10%]" />
                  <col className="w-[17%]" />
                  <col className="w-[6%]" />
                </colgroup>
                <thead>
                  <tr>
                    <th className="label-caps px-4 py-3 text-left">类型</th>
                    <th className="label-caps px-4 py-3 text-left">品牌</th>
                    <th className="label-caps px-4 py-3 text-left">商品</th>
                    <th className="label-caps px-4 py-3 text-left">规格/款式</th>
                    <th className="label-caps px-4 py-3 text-center">订购数量</th>
                    <th className="label-caps px-4 py-3 text-center">进价</th>
                    <th className="label-caps px-4 py-3 text-center">金额</th>
                    <th className="label-caps px-4 py-3 text-left">备注</th>
                    <th className="label-caps px-4 py-3 text-center">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {form.items.map((row, index) => {
                    const skuOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
                    const productOptionsLoading = productLoadingByVehicle[row.vehicle_id] ?? false;
                    const vehicle = vehicleMap[row.vehicle_id];
                    return (
                      <Fragment key={row.tempId}>
                        <tr className="order-line-row" style={{ borderTop: "1px solid var(--color-hairline)" }}>
                          <td className="px-4 py-3 align-middle">
                            <PortalDropdown
                              value={row.product_type}
                              onChange={(value) => handleSelectProductType(row.tempId, value)}
                              options={(["整车", "电池", "配件"] as PurchaseOrderProductType[]).map((item) => ({
                                value: item,
                                label: item,
                              }))}
                              placeholder="选择类型"
                              disabled={readonly}
                              className="order-picker-control order-line-control order-line-control-fill rounded-xl"
                            />
                          </td>
                          <td className="px-4 py-3 align-middle">
                            <PortalDropdown
                              value={row.selected_brand}
                              onChange={(value) => handleSelectBrand(row.tempId, value)}
                              options={brandOptions}
                              placeholder="选择品牌"
                              disabled={readonly || !row.product_type}
                              className="order-picker-control order-line-control order-line-control-fill rounded-xl"
                              picker={{
                                title: "选择品牌",
                                searchPlaceholder: "搜索品牌",
                                columns: [
                                  {
                                    key: "brand",
                                    header: "品牌",
                                    render: (option) => (
                                      <span className="font-medium text-[var(--color-ink)]">{option.label}</span>
                                    ),
                                  },
                                ],
                              }}
                            />
                          </td>
                          <td className="px-4 py-3 align-middle">
                            <PortalDropdown
                              value={row.vehicle_id}
                              onChange={(value) => handleSelectVehicle(row.tempId, value)}
                              options={vehicleSelectOptions.filter((item) => {
                                const optionVehicle = vehicleMap[item.value];
                                if (row.product_type && optionVehicle?.product_type !== row.product_type) return false;
                                if (!row.selected_brand) return true;
                                return optionVehicle?.brand === row.selected_brand;
                              })}
                              placeholder={`选择第 ${index + 1} 个商品`}
                              disabled={readonly || !row.selected_brand || vehicleOptionsQuery.isLoading}
                              className="order-picker-control order-line-control order-line-control-fill rounded-xl"
                              loading={vehicleOptionsQuery.isLoading || vehicleOptionsQuery.isFetching}
                              onOpenChange={(nextOpen) => {
                                if (nextOpen) {
                                  setVehiclePickerBrand(row.selected_brand);
                                  return;
                                }
                                setVehiclePickerBrand("");
                              }}
                              onSearchChange={setVehicleQuery}
                              picker={{
                                title: "选择商品",
                                searchPlaceholder: "搜索商品、品牌、类型或规格",
                                loadingText: "商品加载中...",
                                columns: [
                                  {
                                    key: "model",
                                    header: "商品名称",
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
                                    header: "商品类型",
                                    render: (option) => vehicleMap[option.value]?.product_type ?? "—",
                                  },
                                  {
                                    key: "type",
                                    header: "规格/适配",
                                    render: (option) => getProductVariantLabel(vehicleMap[option.value] ?? {}),
                                  },
                                ],
                              }}
                            />
                          </td>
                          <td className="px-4 py-3 align-middle">
                            {vehicle && vehicle.product_type !== "整车" ? (
                              <div className="order-line-control order-line-control-muted px-3 text-[13px] text-[var(--color-ink-muted)]">
                                {getProductVariantLabel(vehicle)}
                              </div>
                            ) : (
                              <PortalDropdown
                                value={row.selected_color}
                                onChange={(value) => handleSelectColor(row.tempId, value)}
                                options={skuOptions.map((item) => ({
                                  value: item.color ?? "",
                                  label: item.color ?? "标准款",
                                }))}
                                placeholder={
                                  !row.vehicle_id
                                    ? "先选择商品"
                                    : productOptionsLoading
                                      ? "加载款式中"
                                      : "选择规格/款式"
                                }
                                disabled={
                                  readonly ||
                                  !row.vehicle_id ||
                                  productOptionsLoading ||
                                  skuOptions.length === 0
                                }
                                className="order-picker-control order-line-control order-line-control-color"
                              />
                            )}
                          </td>
                          <td className="px-4 py-3 align-middle">
                            <input
                              type="number"
                              min="1"
                              step="1"
                              value={row.quantity}
                              onChange={(e) =>
                                updateRow(row.tempId, (prev) =>
                                  syncAutoLineTotal(prev, { quantity: e.target.value })
                                )
                            }
                            disabled={readonly}
                            className={cn(inputClassName, "order-quantity-input order-line-control-qty text-center")}
                            placeholder="数量"
                          />
                          </td>
                          <td className="px-4 py-3 align-middle">
                            <input
                              type="number"
                              min="0"
                              step="0.01"
                              value={row.unit_cost}
                              onChange={(e) =>
                                updateRow(row.tempId, (prev) =>
                                  syncAutoLineTotal(prev, { unit_cost: e.target.value })
                                )
                              }
                              disabled={readonly}
                              className={cn(inputClassName, "order-money-input order-line-control-money text-right")}
                              placeholder="输入进价"
                            />
                          </td>
                          <td className="px-4 py-3 align-middle">
                            <input
                              type="number"
                              min="0"
                              step="0.01"
                              value={row.line_total}
                              onChange={(e) =>
                                updateRow(row.tempId, (prev) => ({ ...prev, line_total: e.target.value }))
                              }
                              disabled={readonly}
                              className={cn(inputClassName, "order-money-input order-line-control-money text-right")}
                              placeholder="输入金额"
                            />
                          </td>
                          <td className="px-4 py-3 align-middle">
                            <input
                              value={row.remark}
                              onChange={(e) => updateRow(row.tempId, (prev) => ({ ...prev, remark: e.target.value }))}
                              disabled={readonly}
                              className={cn(inputClassName, "order-remark-input")}
                              placeholder="填写备注，可选"
                            />
                          </td>
                          <td className="px-4 py-3 align-middle">
                            {!readonly ? (
                              <div className="flex justify-center">
                                <button
                                  type="button"
                                  onClick={() => removeRow(row.tempId)}
                                  className="order-line-remove-button"
                                >
                                  <Trash2 size={14} />
                                </button>
                              </div>
                            ) : null}
                          </td>
                        </tr>
                        {!readonly && row.tempId === form.items[form.items.length - 1]?.tempId ? (
                          <tr>
                            <td colSpan={9} className="px-4 pb-3 pt-0 text-center">
                              <button
                                type="button"
                                onClick={addRow}
                                className="order-line-add-button"
                                aria-label="新增一行下单明细"
                              >
                                <Plus size={18} strokeWidth={1.8} />
                              </button>
                            </td>
                          </tr>
                        ) : null}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </OrderDialogSection>

          {validationError ? (
            <div
              className="mt-4 flex items-start gap-2 px-4 py-3 text-[13px]"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px solid var(--color-danger)",
                backgroundColor: "var(--color-danger-wash)",
                color: "var(--color-danger)",
              }}
            >
              <AlertCircle size={15} className="mt-0.5" />
              <span>{validationError}</span>
            </div>
          ) : null}
        </OrderDialogBody>

        <OrderDialogFooter>
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <OrderDialogSummary>
              <div className="flex items-center gap-2 tabular-nums">
                <span className="label-caps">应付总金额</span>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={form.payable_total}
                  onChange={(e) => updateForm("payable_total", e.target.value)}
                  disabled={readonly}
                  placeholder="输入总金额"
                  className="input-ink order-line-control order-line-control-money order-summary-input text-right"
                  style={{ color: "var(--color-ink)" }}
                />
              </div>
            </OrderDialogSummary>
            <div className="flex flex-wrap justify-end gap-3">
            <button onClick={isPageMode ? handleReset : onClose} className="btn-outline">
              {resetLabel}
            </button>
            {!readonly ? (
              <button
                onClick={() => void handleSaveDraft()}
                disabled={busy}
                className="btn-outline disabled:opacity-60"
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                保存草稿
              </button>
            ) : null}
            {!readonly ? (
              <button
                onClick={() => void handleConfirm()}
                disabled={busy}
                className="btn-ink disabled:opacity-60"
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : null}
                确认下单
              </button>
            ) : null}
          </div>
          </div>
        </OrderDialogFooter>
    </OrderDialogShell>
    <SupplierQuickCreateDialog
      open={supplierCreateOpen}
      initialName={supplierCreateInitialName}
      onClose={() => setSupplierCreateOpen(false)}
      onCreated={handleSupplierCreated}
    />
    </>
  );
}

const inputClassName = "input-ink order-line-control order-line-control-fill";
