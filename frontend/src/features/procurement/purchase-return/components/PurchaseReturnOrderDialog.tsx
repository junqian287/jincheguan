"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import { Fragment, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, ArchiveX, FileDown, Loader2, Plus, Printer, Save, Trash2 } from "lucide-react";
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
import {
  fetchPurchaseReturnProductOptions,
  fetchPurchaseReturnSourceStockInDetail,
  fetchPurchaseReturnSourceStockInOrders,
} from "@/features/procurement/purchase-return/api/purchase-return";
import {
  PURCHASE_RETURN_PRODUCT_OPTIONS_KEY,
  usePurchaseReturnVehicleOptions,
} from "@/features/procurement/purchase-return/hooks/usePurchaseReturnOrders";
import {
  buildVehicleOptionsFromProducts,
  mergeVehicleOptions,
} from "@/shared/lib/vehicle-option-utils";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { applyCurrentHandlerName } from "@/shared/orders/handlerName";
import { cn, formatPrice } from "@/shared/lib/utils";
import type {
  PurchaseReturnMeta,
  PurchaseReturnOrderDetail,
  PurchaseReturnOrderItemInput,
  PurchaseReturnProductOption,
  PurchaseReturnSourceItem,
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
  source_stock_in_order_id: string;
  source_stock_in_order_no: string;
  supplier_name: string;
  handler_name: string;
  warehouse_name: string;
  remark: string;
  items: DraftRow[];
}

export interface PurchaseReturnDialogPayload {
  return_at?: string;
  source_stock_in_order_id?: string;
  source_stock_in_order_no?: string;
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
  presentation?: OrderDialogPresentation;
  onReset?: () => void;
  onClose: () => void;
  onSaveDraft: (payload: PurchaseReturnDialogPayload) => Promise<void>;
  onConfirm: (payload: PurchaseReturnDialogPayload) => Promise<void>;
  onVoid?: () => Promise<void>;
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

function requiresFrameNumberTracking(vehicleCategory: string | null | undefined) {
  return vehicleCategory === "三轮车" || vehicleCategory === "两轮车";
}

function getRowQuantity(row: DraftRow, requiresFrameTracking: boolean) {
  const frameCount = parseFrameNumbers(row.frame_numbers_text).length;
  if (requiresFrameTracking) return frameCount;
  return parseQuantity(row.quantity) ?? frameCount;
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
    source_stock_in_order_id: "",
    source_stock_in_order_no: "",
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
    source_stock_in_order_id: order.source_stock_in_order_id ?? "",
    source_stock_in_order_no: order.source_stock_in_order_no ?? "",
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
  presentation = "dialog",
  onReset,
  onClose,
  onSaveDraft,
  onConfirm,
  onVoid,
  onPrint,
  onExport,
}: PurchaseReturnOrderDialogProps) {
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
  const [vehicleOptionCache, setVehicleOptionCache] = useState<
    Record<string, PurchaseReturnVehicleOption>
  >({});
  const canCreateSupplier = hasPermission(user, "counterparties.manage");
  const deferredVehicleQuery = useDeferredValue(vehicleQuery);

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
  const vehicleOptionsQuery = usePurchaseReturnVehicleOptions(deferredVehicleQuery.trim(), open);
  const sourceStockInOrdersQuery = useQuery({
    queryKey: ["purchaseReturnSourceStockInOrders", form.supplier_name.trim()],
    queryFn: () =>
      fetchPurchaseReturnSourceStockInOrders({
        supplier_name: form.supplier_name.trim() || undefined,
        limit: 200,
      }),
    enabled: open && !readonly,
    staleTime: 15_000,
  });
  const sourceStockInDetailQuery = useQuery({
    queryKey: ["purchaseReturnSourceStockInDetail", form.source_stock_in_order_id],
    queryFn: () => fetchPurchaseReturnSourceStockInDetail(form.source_stock_in_order_id),
    enabled: open && !readonly && Boolean(form.source_stock_in_order_id),
    staleTime: 10_000,
  });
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
  const fetchedProductOptionsByVehicle = useMemo(() => {
    const map: Record<string, PurchaseReturnProductOption[]> = {};
    selectedVehicleIds.forEach((vehicleId, index) => {
      map[vehicleId] = productOptionQueries[index]?.data ?? [];
    });
    return map;
  }, [productOptionQueries, selectedVehicleIds]);
  const sourceProducts = useMemo(
    () => (readonly ? [] : sourceStockInDetailQuery.data?.items ?? []),
    [readonly, sourceStockInDetailQuery.data?.items]
  );
  const hasLoadedSourceDetail = Boolean(form.source_stock_in_order_id) && sourceStockInDetailQuery.isSuccess;
  const sourceProductOptionsByVehicle = useMemo(() => {
    const map: Record<string, PurchaseReturnSourceItem[]> = {};
    for (const item of sourceProducts) {
      map[item.vehicle_id] = [...(map[item.vehicle_id] ?? []), item];
    }
    return map;
  }, [sourceProducts]);
  const productOptionsByVehicle = useMemo(() => {
    if (hasLoadedSourceDetail) {
      return sourceProductOptionsByVehicle;
    }
    return fetchedProductOptionsByVehicle;
  }, [
    fetchedProductOptionsByVehicle,
    hasLoadedSourceDetail,
    sourceProductOptionsByVehicle,
  ]);
  const productLoadingByVehicle = useMemo(() => {
    const map: Record<string, boolean> = {};
    selectedVehicleIds.forEach((vehicleId, index) => {
      map[vehicleId] = Boolean(productOptionQueries[index]?.isLoading);
    });
    if (form.source_stock_in_order_id && sourceStockInDetailQuery.isLoading) {
      for (const vehicleId of selectedVehicleIds) map[vehicleId] = true;
    }
    return map;
  }, [
    form.source_stock_in_order_id,
    productOptionQueries,
    selectedVehicleIds,
    sourceStockInDetailQuery.isLoading,
  ]);
  const products = useMemo(
    () => {
      const fetchedProducts = Object.values(fetchedProductOptionsByVehicle).flat();
      if (sourceProducts.length === 0) return fetchedProducts;
      const sourceSkuIds = new Set(sourceProducts.map((item) => item.sku_id));
      return [
        ...sourceProducts,
        ...fetchedProducts.filter((item) => !sourceSkuIds.has(item.sku_id)),
      ];
    },
    [fetchedProductOptionsByVehicle, sourceProducts]
  );
  const sourceProductMap = useMemo(
    () => Object.fromEntries(sourceProducts.map((item) => [item.sku_id, item])) as Record<string, PurchaseReturnSourceItem>,
    [sourceProducts]
  );
  const selectedVehicleFallbackOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        products,
        (product): PurchaseReturnVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.model_name,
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
  const sourceVehicleOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        sourceProducts,
        (product): PurchaseReturnVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.model_name,
          brand: product.brand,
          model_name: product.model_name,
          vehicle_category: product.vehicle_category,
          vehicle_type: product.vehicle_type,
          battery_spec: product.battery_spec,
          default_unit_cost: product.default_unit_cost,
        })
      ),
    [sourceProducts]
  );
  const metaVehicleOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        meta?.product_options,
        (product): PurchaseReturnVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.model_name,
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
        hasLoadedSourceDetail
          ? sourceVehicleOptions
          : vehicleOptionsQuery.data,
        selectedVehicleIds,
        vehicleOptionCache,
        [...selectedVehicleFallbackOptions, ...metaVehicleOptions]
      ),
    [
      hasLoadedSourceDetail,
      metaVehicleOptions,
      selectedVehicleFallbackOptions,
      selectedVehicleIds,
      sourceVehicleOptions,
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

  useEffect(() => {
    if (!open) return undefined;

    return setAssistantPageContextOverride({
      resource_type: order?.id ? "purchase_return_order" : "purchase_return_form",
      resource_id: order?.id ?? null,
      filters: {
        order_id: order?.id ?? null,
        order_no: order?.order_no ?? null,
        supplier_name: form.supplier_name.trim() || null,
        warehouse_name: form.warehouse_name.trim() || null,
        handler_name: form.handler_name.trim() || null,
        remark: form.remark.trim() || null,
        purchase_return_form_items: form.items
          .map((row) => {
            const product = row.sku_id ? productMap[row.sku_id] ?? null : null;
            const vehicle = row.vehicle_id ? vehicleMap[row.vehicle_id] ?? null : null;
            const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
            const quantity = frameNumbers.length > 0 ? frameNumbers.length : parseQuantity(row.quantity);
            return {
              sku_id: row.sku_id || null,
              product_query: product?.model_name ?? vehicle?.model_name ?? null,
              color: row.selected_color || product?.color || null,
              quantity,
              unit_cost: parseMoney(row.unit_cost) ?? null,
              frame_numbers: frameNumbers,
            };
          })
          .filter((item) => item.sku_id || item.product_query || item.frame_numbers.length > 0),
      },
    });
  }, [form, open, order?.id, order?.order_no, productMap, vehicleMap]);

  const supplierOptions = (meta?.suppliers ?? []).map((supplier) => ({
    value: supplier,
    label: supplier,
  }));
  const sourceStockInOptions: DropdownOption[] = (sourceStockInOrdersQuery.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.order_no} · ${item.warehouse_name} · ${item.total_quantity} 台`,
    searchText: `${item.order_no} ${item.supplier_name ?? ""} ${item.warehouse_name}`,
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

  function handleOpenSupplierCreate(searchInput: string) {
    setSupplierCreateInitialName(searchInput.trim());
    setSupplierCreateOpen(true);
  }

  function handleSupplierCreated(supplierName: string) {
    updateForm("supplier_name", supplierName);
  }

  function handleSelectSourceStockInOrder(sourceId: string) {
    const source = sourceStockInOrdersQuery.data?.find((item) => item.id === sourceId);
    setForm((prev) => ({
      ...prev,
      source_stock_in_order_id: sourceId,
      source_stock_in_order_no: source?.order_no ?? prev.source_stock_in_order_no,
      supplier_name: source?.supplier_name ?? prev.supplier_name,
      warehouse_name: source?.warehouse_name ?? prev.warehouse_name,
    }));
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
    const nextRequiresFrameTracking = requiresFrameNumberTracking(vehicle.vehicle_category);
    updateRow(tempId, (row) => ({
      ...row,
      vehicle_id: vehicleId,
      selected_color: colorOptions.length > 0 ? "" : noColorSku?.color ?? "",
      sku_id: colorOptions.length > 0 ? "" : noColorSku?.sku_id ?? "",
      quantity: nextRequiresFrameTracking ? "" : row.quantity,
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
    if (!form.source_stock_in_order_id) errors.push("请先选择来源入库单");
    if (!form.supplier_name.trim()) errors.push("请填写供应商");
    if (!form.handler_name.trim()) errors.push("请填写经办人");
    if (cleanedRows.length === 0) errors.push("请至少添加一条商品明细");

    const items: PurchaseReturnOrderItemInput[] = cleanedRows.map((row, index) => {
      const skuOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
      const product = row.sku_id ? productMap[row.sku_id] : undefined;
      const vehicle = vehicleMap[row.vehicle_id];
      const requiresFrameTracking = requiresFrameNumberTracking(
        product?.vehicle_category ?? vehicle?.vehicle_category
      );
      const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
      if (!row.vehicle_id) errors.push(`第 ${index + 1} 行未选择车型`);
      if (skuOptions.some((item) => item.color) && !row.sku_id) {
        errors.push(`第 ${index + 1} 行未选择颜色`);
      }
      if (!row.sku_id) errors.push(`第 ${index + 1} 行商品选择不完整`);
      const quantity = requiresFrameTracking ? frameNumbers.length : parseQuantity(row.quantity) ?? frameNumbers.length;
      if (!Number.isInteger(quantity) || quantity <= 0) {
        errors.push(
          requiresFrameTracking
            ? `第 ${index + 1} 行请录入车架号，数量会自动生成`
            : `第 ${index + 1} 行请填写退货数量`
        );
      }
      const unitCost = parseMoney(row.unit_cost);
      if (row.unit_cost.trim() && (unitCost === undefined || unitCost < 0)) errors.push(`第 ${index + 1} 行单价格式不正确`);
      if (!requiresFrameTracking && frameNumbers.length > 0) {
        errors.push(`第 ${index + 1} 行当前商品无需录入车架号`);
      }
      const sourceProduct = row.sku_id ? sourceProductMap[row.sku_id] : undefined;
      if (hasLoadedSourceDetail && row.sku_id && !sourceProduct) {
        errors.push(`第 ${index + 1} 行商品不属于来源入库单或已不可退`);
      }
      if (sourceProduct && requiresFrameTracking) {
        const allowedFrames = new Set(sourceProduct.available_frame_numbers);
        const invalidFrame = frameNumbers.find((frameNumber) => !allowedFrames.has(frameNumber));
        if (invalidFrame) errors.push(`第 ${index + 1} 行车架号不在来源入库单可退范围：${invalidFrame}`);
      }
      if (sourceProduct && !requiresFrameTracking && quantity > sourceProduct.available_quantity) {
        errors.push(`第 ${index + 1} 行退货数量超过来源入库单可退数量`);
      }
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
      source_stock_in_order_id: form.source_stock_in_order_id || undefined,
      source_stock_in_order_no: form.source_stock_in_order_no || undefined,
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
      if (!isPageMode) onClose();
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "保存草稿失败");
    }
  }

  async function handleConfirm() {
    try {
      setValidationError(null);
      const payload = buildPayload();
      const frameNumbers = payload.items.flatMap((item) => item.frame_numbers ?? []);
      const ok = window.confirm(
        [
          "确认采购退货？",
          `来源入库单：${form.source_stock_in_order_no || form.source_stock_in_order_id}`,
          `库存影响：减少 ${summary.quantity} 台，仓库 ${form.warehouse_name}`,
          `财务影响：生成供应商应退 ¥${formatPrice(summary.amount)}`,
          `车架号：${frameNumbers.length > 0 ? frameNumbers.join("、") : "按数量处理"}`,
        ].join("\n")
      );
      if (!ok) return;
      await onConfirm(payload);
      if (!isPageMode) onClose();
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "确认退货失败");
    }
  }

  async function handleVoid() {
    if (!order || !onVoid) return;
    const ok = window.confirm(
      [
        `确认作废采购退货单 ${order.order_no}？`,
        "系统会反向恢复库存、单车状态，并冲销关联财务记录。",
        "如果车架号已经发生后续流转，后端会拒绝作废。",
      ].join("\n")
    );
    if (!ok) return;
    await onVoid();
  }

  const summary = form.items.reduce(
    (acc, row) => {
      const product = row.sku_id ? productMap[row.sku_id] : undefined;
      const vehicle = vehicleMap[row.vehicle_id];
      const quantity = getRowQuantity(
        row,
        requiresFrameNumberTracking(product?.vehicle_category ?? vehicle?.vehicle_category)
      );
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

  const titleText = mode === "create" ? "新建采购退货单" : mode === "edit" ? "编辑采购退货单" : "采购退货单详情";
  const resetLabel = readonly ? "关闭" : isPageMode ? (mode === "edit" ? "放弃填写" : "清空") : "取消";

  return (
    <>
    <OrderDialogShell presentation={presentation} onOverlayClick={onClose}>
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
                {order.status === "已退货" && onVoid ? (
                  <button onClick={() => void handleVoid()} className="btn-outline" style={{ color: "var(--color-danger)" }}>
                    <ArchiveX size={14} />
                    作废
                  </button>
                ) : null}
              </>
            ) : null
          }
        />

        <OrderDialogBody>
            <OrderDialogInfoSection>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-[150px_260px_220px_180px_220px] md:items-end">
                <OrderDialogField label="退货日期">
                  <input type="date" value={form.return_date} onChange={(e) => updateForm("return_date", e.target.value)} className={compactInputClassName()} disabled={readonly} />
                </OrderDialogField>
                <OrderDialogField label="来源入库单">
                  <PortalDropdown
                    value={form.source_stock_in_order_id}
                    onChange={handleSelectSourceStockInOrder}
                    options={sourceStockInOptions}
                    placeholder={sourceStockInOrdersQuery.isLoading ? "加载来源单..." : "选择已入库单"}
                    className={compactInputClassName()}
                    disabled={readonly || sourceStockInOrdersQuery.isLoading}
                    loading={sourceStockInOrdersQuery.isLoading}
                    picker={{
                      title: "选择来源入库单",
                      searchPlaceholder: "搜索单号、供应商或仓库",
                      columns: [
                        {
                          key: "stock_in",
                          header: "入库单",
                          render: (option) => (
                            <span className="font-mono text-[var(--color-ink)]">{option.label}</span>
                          ),
                        },
                      ],
                    }}
                  />
                </OrderDialogField>
                <OrderDialogField label="供应商">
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
                  <input value={form.handler_name} readOnly className={compactInputClassName()} disabled />
                </OrderDialogField>
                <OrderDialogField label="仓库">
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
                </OrderDialogField>
              </div>
            </OrderDialogInfoSection>

            <OrderDialogSection
              title="退货商品明细"
            >
              <div className="min-h-full overflow-x-auto">
                <table className="order-line-table w-full min-w-[980px] table-fixed text-[13px]">
                  <thead>
                    <tr>
                      <th className="label-caps w-[28%] px-5 py-3 text-left">商品信息</th>
                      <th className="label-caps w-[10%] px-4 py-3 text-center">颜色</th>
                      <th className="label-caps w-[20%] px-4 py-3 text-left">车架号</th>
                      <th className="label-caps w-[9%] px-4 py-3 text-center">当前库存</th>
                      <th className="label-caps w-[8%] px-4 py-3 text-center">数量</th>
                      <th className="label-caps w-[9%] px-4 py-3 text-center">单价</th>
                      <th className="label-caps w-[10%] px-4 py-3 text-center">小计</th>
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
                      const vehicle = vehicleMap[row.vehicle_id];
                      const rowRequiresFrameTracking = requiresFrameNumberTracking(
                        product?.vehicle_category ?? vehicle?.vehicle_category
                      );
                      const frameInputDisabled = readonly || (Boolean(row.sku_id) && !rowRequiresFrameTracking);
                      const quantity = getRowQuantity(row, rowRequiresFrameTracking);
                      const unitCost = parseMoney(row.unit_cost) ?? 0;
                      const lineTotal = Number.isInteger(quantity) && quantity > 0 ? quantity * unitCost : 0;
                      return (
                        <Fragment key={row.tempId}>
                        <tr className="order-line-row" style={{ borderTop: "1px solid var(--color-hairline)" }}>
                          <td className="px-5 py-4">
                            <div>
                              <PortalDropdown
                                value={row.vehicle_id}
                                onChange={(value) => handleSelectVehicle(row.tempId, value)}
                                options={vehicleSelectOptions}
                                placeholder="选择车型"
                                className="order-picker-control order-line-control order-line-control-fill"
                                disabled={readonly || vehicleOptionsQuery.isLoading}
                                loading={vehicleOptionsQuery.isLoading || vehicleOptionsQuery.isFetching}
                                onOpenChange={(nextOpen) => {
                                  if (!nextOpen) setVehicleQuery("");
                                }}
                                onSearchChange={setVehicleQuery}
                                picker={{
                                  title: "选择车型",
                                  searchPlaceholder: "搜索车型、品牌或分类",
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
                          <td className="px-4 py-4 align-middle">
                            <div className="flex items-center justify-center">
                              <PortalDropdown
                                value={colorValue}
                                onChange={(value) => handleSelectColor(row.tempId, value)}
                                options={colorSelectOptions}
                                  placeholder={
                                    !row.vehicle_id
                                    ? "先选择车型"
                                    : productOptionsLoading
                                      ? "加载颜色中"
                                      : colorOptions.length > 0
                                        ? "选择颜色"
                                        : "无可选颜色"
                                }
                                className="order-picker-control order-line-control order-line-control-color"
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
                                updateRow(row.tempId, (current) => {
                                  const normalizedText = normalizeFrameNumbersInput(e.target.value);
                                  const currentProduct = current.sku_id ? productMap[current.sku_id] : undefined;
                                  const currentVehicle = vehicleMap[current.vehicle_id];
                                  const currentRequiresFrameTracking = requiresFrameNumberTracking(
                                    currentProduct?.vehicle_category ?? currentVehicle?.vehicle_category
                                  );
                                  const frameCount = parseFrameNumbers(normalizedText).length;
                                  return {
                                    ...current,
                                    frame_numbers_text: normalizedText,
                                    quantity: currentRequiresFrameTracking
                                      ? frameCount > 0
                                        ? String(frameCount)
                                        : ""
                                      : current.quantity,
                                  };
                                })
                              }
                              className={cn(inputClassName(), "order-picker-control order-line-control-frame")}
                              placeholder={
                                !row.sku_id
                                  ? "先选择商品"
                                  : rowRequiresFrameTracking
                                    ? "录入车架号后自动生成数量"
                                    : "无需车架号"
                              }
                              readOnly={frameInputDisabled}
                              disabled={frameInputDisabled}
                            />
                          </td>
                          <td className="px-4 py-4 text-center align-top">
                            <span className="pill font-mono tabular-nums">
                              {product ? `${product.current_stock} 台` : "—"}
                            </span>
                          </td>
                          <td className="px-4 py-4 align-top">
                            {readonly || rowRequiresFrameTracking ? (
                              <div
                                className="order-line-control order-line-control-qty order-line-control-box justify-center font-mono tabular-nums"
                                style={{
                                  backgroundColor: "var(--color-ink-wash)",
                                  color: "var(--color-ink)",
                                }}
                              >
                                {quantity > 0 ? quantity : rowRequiresFrameTracking ? "自动" : "—"}
                              </div>
                            ) : (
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
                                className={cn(inputClassName(), "order-quantity-input order-line-control-qty text-center")}
                                placeholder="台数"
                              />
                            )}
                          </td>
                          <td className="px-4 py-4 align-top">
                            <div className="relative order-line-control-money">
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
                                className={cn(inputClassName(), "order-money-input pl-7 text-center")}
                                readOnly={readonly}
                                placeholder="输入单价"
                              />
                            </div>
                          </td>
                          <td className="px-4 py-4 text-center align-top">
                            <div className="order-line-control order-line-control-money order-line-control-muted justify-center font-mono tabular-nums">
                              ¥{formatPrice(lineTotal)}
                            </div>
                          </td>
                          <td className="px-4 py-4 text-center align-top">
                            <button
                              onClick={() => removeRow(row.tempId)}
                              disabled={readonly}
                              className="order-line-remove-button disabled:cursor-not-allowed disabled:opacity-40"
                            >
                              <Trash2 size={15} />
                            </button>
                          </td>
                        </tr>
                        {!readonly && row.tempId === form.items[form.items.length - 1]?.tempId ? (
                          <tr>
                            <td colSpan={8} className="px-4 pb-3 pt-0 text-center">
                              <button
                                type="button"
                                onClick={addRow}
                                className="order-line-add-button"
                                aria-label="新增一行退货商品明细"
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

        </OrderDialogBody>

        <OrderDialogFooter>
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
            <OrderDialogSummary>
              <div className="flex flex-wrap items-center gap-5 tabular-nums">
                <span className="label-caps">合计</span>
                <span>
                  车型数
                  <strong className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>
                    {summary.vehicleTypes}
                  </strong>
                </span>
                <span>
                  总数量
                  <strong className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>
                    {summary.quantity}
                  </strong>
                </span>
                <span>
                  合计金额
                  <strong className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>
                    ¥{formatPrice(summary.amount)}
                  </strong>
                </span>
              </div>
            </OrderDialogSummary>
            <div className="flex flex-wrap justify-end gap-3">
              <button onClick={isPageMode ? handleReset : onClose} className="btn-outline">
                {resetLabel}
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

function inputClassName() {
  return "input-ink order-line-control order-line-control-fill";
}

function compactInputClassName() {
  return "input-ink order-line-control order-line-control-fill px-3";
}
