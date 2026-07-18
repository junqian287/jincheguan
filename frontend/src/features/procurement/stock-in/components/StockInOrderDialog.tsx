"use client";

import { useQueries } from "@tanstack/react-query";
import { Fragment, type ChangeEvent, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, Camera, FileDown, Loader2, Plus, Printer, Save, Trash2, X } from "lucide-react";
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
  fetchStockInProductOptions,
  recognizeStockInVinFromImage,
} from "@/features/procurement/stock-in/api/stock-in";
import {
  STOCK_IN_PRODUCT_OPTIONS_KEY,
  useStockInVehicleOptions,
} from "@/features/procurement/stock-in/hooks/useStockInOrders";
import { canCompanyAdminConfirmStockInDirectly } from "@/features/procurement/stock-in/lib/permissions";
import {
  buildVehicleOptionsFromProducts,
  mergeVehicleOptions,
} from "@/shared/lib/vehicle-option-utils";
import { useBrands } from "@/features/catalog/inventory/hooks/useVehicles";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { applyCurrentHandlerName } from "@/shared/orders/handlerName";
import { cn, formatPrice } from "@/shared/lib/utils";
import {
  formatProcurementQuantity,
  getProductVariantLabel,
} from "@/features/procurement/lib/product-presentation";
import type {
  StockInMeta,
  StockInOrderDetail,
  StockInOrderItemInput,
  StockInOrderStatus,
  StockInProductOption,
  StockInProductType,
  StockInVehicleOption,
  StockInVinOcrResult,
} from "@/features/procurement/stock-in/types/stock-in";

type DialogMode = "create" | "edit" | "view";

interface DraftRow {
  tempId: string;
  product_type: StockInProductType | "";
  selected_brand: string;
  vehicle_id: string;
  selected_color: string;
  sku_id: string;
  quantity: string;
  unit_cost: string;
  frame_numbers_text: string;
}

interface FormState {
  inbound_date: string;
  supplier_name: string;
  handler_name: string;
  warehouse_name: string;
  items: DraftRow[];
}

interface VinOcrDisplayResult extends StockInVinOcrResult {
  file_name: string;
}

interface StockInOrderDialogProps {
  open: boolean;
  mode: DialogMode;
  order: StockInOrderDetail | null;
  meta: StockInMeta | undefined;
  busy: boolean;
  presentation?: OrderDialogPresentation;
  onReset?: () => void;
  onClose: () => void;
  onSaveDraft: (payload: DialogPayload) => Promise<StockInOrderDetail>;
  onConfirm: (payload: DialogPayload) => Promise<StockInOrderDetail>;
  onReject?: (reason: string) => Promise<StockInOrderDetail>;
  onPrint?: () => void;
  onExport?: () => void;
}

export interface DialogPayload {
  inbound_at?: string;
  supplier_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  items: StockInOrderItemInput[];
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
    frame_numbers_text: "",
    ...overrides,
  };
}

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function toInputDate(value: string | null | undefined) {
  if (!value) return todayString();
  return value.slice(0, 10);
}

function toInboundIso(value: string) {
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
    .filter(Boolean);
}

function getAllowedFrameNumberLengths(vehicleCategory: string | null | undefined) {
  if (vehicleCategory === "三轮车") return [17];
  if (vehicleCategory === "两轮车") return [15, 17];
  return null;
}

function formatFrameNumberLengthLabel(lengths: number[] | null) {
  return lengths?.join(" 或 ") ?? "";
}

function normalizeFrameNumbersInput(value: string) {
  return value
    .toUpperCase()
    .replace(/\r/g, "")
    .replace(/[ \t]+/g, ",")
    .replace(/[^A-Z0-9,\n，]/g, "");
}

function formatFrameNumbersForEditor(value: string) {
  return parseFrameNumbers(value).join("\n");
}

function getFrameNumberStats(value: string, allowedLengths: number[] | null) {
  const frameNumbers = parseFrameNumbers(value);
  const seen = new Set<string>();
  const duplicates = new Set<string>();

  frameNumbers.forEach((frameNumber) => {
    if (seen.has(frameNumber)) {
      duplicates.add(frameNumber);
      return;
    }
    seen.add(frameNumber);
  });

  const invalidLengthCount = allowedLengths?.length
    ? frameNumbers.filter((frameNumber) => !allowedLengths.includes(frameNumber.length)).length
    : 0;

  return {
    count: frameNumbers.length,
    duplicates,
    invalidLengthCount,
  };
}

function parseQuantity(value: string) {
  const num = Number(value);
  return Number.isInteger(num) && num > 0 ? num : null;
}

function rowHasContent(row: DraftRow) {
  return Boolean(
    row.vehicle_id ||
      row.selected_color ||
      row.sku_id ||
      row.quantity ||
      row.unit_cost ||
      row.frame_numbers_text.trim()
  );
}

function getRowQuantity(
  row: DraftRow,
  {
    fallbackQuantity = 0,
    requiresFrameTracking = false,
  }: { fallbackQuantity?: number; requiresFrameTracking?: boolean } = {}
) {
  const frameCount = parseFrameNumbers(row.frame_numbers_text).length;
  if (requiresFrameTracking) {
    return frameCount > 0 ? frameCount : fallbackQuantity;
  }
  const manualQuantity = parseQuantity(row.quantity);
  if (manualQuantity) return manualQuantity;
  if (frameCount > 0) return frameCount;
  return fallbackQuantity;
}

function mapOrderToForm(order: StockInOrderDetail | null, meta: StockInMeta | undefined): FormState {
  if (!order) {
    return {
      inbound_date: todayString(),
      supplier_name: "",
      handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
      warehouse_name: pickWarehouseName(undefined, meta?.warehouses),
      items: [makeRow()],
    };
  }

  return {
    inbound_date: toInputDate(order.inbound_at),
    supplier_name: order.supplier_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(order.warehouse_name, meta?.warehouses),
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
              unit_cost: item.unit_cost ?? "",
              frame_numbers_text: item.frame_numbers.join(","),
            })
          )
        : [makeRow()],
  };
}

function getFingerprint(form: FormState) {
  return JSON.stringify({
    inbound_date: form.inbound_date,
    supplier_name: form.supplier_name.trim(),
    handler_name: form.handler_name.trim(),
    warehouse_name: form.warehouse_name.trim(),
    items: form.items.map((row) => ({
      product_type: row.product_type,
      selected_brand: row.selected_brand,
      vehicle_id: row.vehicle_id,
      selected_color: row.selected_color,
      sku_id: row.sku_id,
      quantity: row.quantity,
      unit_cost: row.unit_cost,
      frame_numbers_text: row.frame_numbers_text,
    })),
  });
}

function findProduct(
  products: StockInProductOption[] | undefined,
  skuId: string
) {
  return products?.find((item) => item.sku_id === skuId);
}

function getStatusTone(status: StockInOrderStatus) {
  if (status === "已入库") return "pill-success";
  if (status === "已作废") return "pill-danger";
  return "";
}

export function StockInOrderDialog({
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
  onReject,
  onPrint,
  onExport,
}: StockInOrderDialogProps) {
  const { user } = useAuth();
  const currentHandlerName = user?.real_name?.trim() || meta?.handlers[0] || DEFAULT_HANDLER;
  const canViewCost = hasPermission(user, "cost.view");
  const canApproveStockIn = hasPermission(user, "purchase.approve") || hasPermission(user, "purchase.manage");
  const canConfirmDirectly = canCompanyAdminConfirmStockInDirectly(user);
  const readOnly = mode === "view";
  const isPageMode = presentation === "page";
  const handleReset = onReset ?? onClose;
  const currentHandlerNameRef = useRef(currentHandlerName);
  const frameOcrInputRef = useRef<HTMLInputElement | null>(null);
  const [form, setForm] = useState<FormState>(() =>
    applyCurrentHandlerName(mapOrderToForm(order, meta), currentHandlerName, readOnly)
  );
  const [initialFingerprint, setInitialFingerprint] = useState(() =>
    getFingerprint(applyCurrentHandlerName(mapOrderToForm(order, meta), currentHandlerName, readOnly))
  );
  const [validationError, setValidationError] = useState<string | null>(null);
  const [supplierCreateOpen, setSupplierCreateOpen] = useState(false);
  const [supplierCreateInitialName, setSupplierCreateInitialName] = useState("");
  const [closePromptOpen, setClosePromptOpen] = useState(false);
  const [frameEditorRowId, setFrameEditorRowId] = useState<string | null>(null);
  const [vinOcrPending, setVinOcrPending] = useState(false);
  const [vinOcrResults, setVinOcrResults] = useState<VinOcrDisplayResult[]>([]);
  const [vehicleQuery, setVehicleQuery] = useState("");
  const [vehiclePickerBrand, setVehiclePickerBrand] = useState("");
  const [vehicleOptionCache, setVehicleOptionCache] = useState<
    Record<string, StockInVehicleOption>
  >({});
  const deferredVehicleQuery = useDeferredValue(vehicleQuery);
  const vehicleSearchTerm = deferredVehicleQuery.trim() || vehiclePickerBrand.trim();
  const { data: brands = [] } = useBrands("全部");
  const canCreateSupplier = hasPermission(user, "counterparties.manage");

  useEffect(() => {
    currentHandlerNameRef.current = currentHandlerName;
  }, [currentHandlerName]);

  useEffect(() => {
    if (!open) return;
    const next = applyCurrentHandlerName(
      mapOrderToForm(order, meta),
      currentHandlerNameRef.current,
      readOnly
    );
    setForm(next);
    setInitialFingerprint(getFingerprint(next));
    setValidationError(null);
    setClosePromptOpen(false);
    setVinOcrPending(false);
    setVinOcrResults([]);
    setVehicleQuery("");
    setVehiclePickerBrand("");
    setVehicleOptionCache({});
  }, [open, order, meta, readOnly]);

  useEffect(() => {
    if (!open || readOnly) return;
    setForm((prev) => {
      const next = applyCurrentHandlerName(prev, currentHandlerName, readOnly);
      if (next === prev) return prev;
      const previousFingerprint = getFingerprint(prev);
      setInitialFingerprint((currentInitialFingerprint) =>
        currentInitialFingerprint === previousFingerprint
          ? getFingerprint(next)
          : currentInitialFingerprint
      );
      return next;
    });
  }, [currentHandlerName, open, readOnly]);

  const selectedVehicleIds = useMemo(
    () => Array.from(new Set(form.items.map((item) => item.vehicle_id).filter(Boolean))),
    [form.items]
  );
  const vehicleOptionsQuery = useStockInVehicleOptions(vehicleSearchTerm, open);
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
      queryKey: [STOCK_IN_PRODUCT_OPTIONS_KEY, vehicleId],
      queryFn: () => fetchStockInProductOptions(vehicleId),
      enabled: open,
      staleTime: 30_000,
    })),
  });
  const productOptionsByVehicle = useMemo(() => {
    const map: Record<string, StockInProductOption[]> = {};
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
        (product): StockInVehicleOption => ({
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
          available: product.available,
          unavailable_reason: product.unavailable_reason,
        })
      ),
    [productOptionsByVehicle]
  );
  const metaVehicleOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        meta?.product_options,
        (product): StockInVehicleOption => ({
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
          available: product.available,
          unavailable_reason: product.unavailable_reason,
        })
      ),
    [meta?.product_options]
  );
  const resolvedVehicleOptions = useMemo(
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
      Object.fromEntries(resolvedVehicleOptions.map((item) => [item.vehicle_id, item])) as Record<
        string,
        StockInVehicleOption
      >,
    [resolvedVehicleOptions]
  );

  useEffect(() => {
    if (!open || readOnly) return;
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
  }, [open, productOptionsByVehicle, readOnly]);

  useEffect(() => {
    if (!open) return undefined;

    return setAssistantPageContextOverride({
      resource_type: order?.id ? "stock_in_order" : "stock_in_form",
      resource_id: order?.id ?? null,
      filters: {
        order_id: order?.id ?? null,
        order_no: order?.order_no ?? null,
        supplier_name: form.supplier_name.trim() || null,
        warehouse_name: form.warehouse_name.trim() || null,
        handler_name: form.handler_name.trim() || null,
        stock_in_form_items: form.items
          .map((row) => {
            const product = row.sku_id ? findProduct(productOptionsByVehicle[row.vehicle_id], row.sku_id) : null;
            const vehicle = row.vehicle_id ? vehicleMap[row.vehicle_id] ?? null : null;
            const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
            const manualQuantity = parseQuantity(row.quantity);
            const quantity = frameNumbers.length > 0 ? frameNumbers.length : manualQuantity;
            return {
              sku_id: row.sku_id || null,
              product_type: row.product_type || null,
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
  }, [form, open, order?.id, order?.order_no, productOptionsByVehicle, vehicleMap]);

  if (!open) return null;
  const brandOptions = Array.from(
    new Set([
      ...brands,
      ...form.items.map((item) => item.selected_brand).filter(Boolean),
    ])
  )
    .sort((left, right) => left.localeCompare(right, "zh-CN"))
    .map((brand) => ({ value: brand, label: brand }));
  const supplierOptions = (meta?.suppliers ?? []).map((supplier) => ({
    value: supplier,
    label: supplier,
  }));
  const warehouseOptions = buildWarehouseOptions(meta?.warehouses, form.warehouse_name);
  const unavailableVehicleCount = resolvedVehicleOptions.filter((item) => item.available === false).length;
  const vehicleSelectOptions: DropdownOption[] = resolvedVehicleOptions.map((item) => ({
    value: item.vehicle_id,
    label: `${item.label}${item.available === false ? "（未配置 SKU）" : ""}`,
    disabled: item.available === false,
    searchText: `${item.product_type} ${item.brand} ${item.model_name} ${item.vehicle_category} ${item.vehicle_type ?? ""} ${item.battery_spec ?? ""} ${item.compatible_model ?? ""}`,
  }));
  const status = order?.status ?? "草稿";
  const dirty = getFingerprint(form) !== initialFingerprint;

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

  function handleSelectVehicle(tempId: string, vehicleId: string) {
    const vehicle = vehicleMap[vehicleId];
    if (!vehicle || vehicle.available === false) return;

    const skuOptions = productOptionsByVehicle[vehicleId] ?? [];
    const colorOptions = skuOptions.filter((item) => item.color);
    const noColorSku = skuOptions.find((item) => !item.color);
    const nextRequiresFrameTracking = vehicle.requires_frame_tracking;

    updateRow(tempId, (row) => ({
      ...row,
      product_type: vehicle.product_type,
      selected_brand: vehicle.brand,
      vehicle_id: vehicleId,
      selected_color: colorOptions.length > 0 ? "" : noColorSku?.color ?? "",
      sku_id: colorOptions.length > 0 ? "" : noColorSku?.sku_id ?? "",
      quantity: nextRequiresFrameTracking ? "" : row.quantity,
      unit_cost:
        row.unit_cost || !vehicle.default_unit_cost ? row.unit_cost : vehicle.default_unit_cost,
    }));
  }

  function handleSelectProductType(tempId: string, productType: string) {
    updateRow(tempId, (row) => ({
      ...row,
      product_type: productType as StockInProductType,
      selected_brand: "",
      vehicle_id: "",
      selected_color: "",
      sku_id: "",
      quantity: "",
      unit_cost: "",
      frame_numbers_text: "",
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
      frame_numbers_text: "",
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
        unit_cost:
          row.unit_cost || !matchedSku?.default_unit_cost ? row.unit_cost : matchedSku.default_unit_cost,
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

  function openFrameEditor(tempId: string) {
    const vehicleId = form.items.find((row) => row.tempId === tempId)?.vehicle_id;
    const vehicle = vehicleId ? vehicleMap[vehicleId] : undefined;
    if (!vehicle?.requires_frame_tracking) return;
    updateRow(tempId, (row) => ({
      ...row,
      frame_numbers_text: formatFrameNumbersForEditor(row.frame_numbers_text),
    }));
    setVinOcrResults([]);
    setFrameEditorRowId(tempId);
  }

  async function handleVinOcrFiles(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    const targetRowId = frameEditorRowId;
    const currentRow = targetRowId
      ? form.items.find((item) => item.tempId === targetRowId)
      : null;
    if (!targetRowId || !currentRow || files.length === 0) return;

    setVinOcrPending(true);
    setValidationError(null);
    try {
      const existingFrameNumbers = parseFrameNumbers(currentRow.frame_numbers_text);
      const seenFrameNumbers = new Set(existingFrameNumbers);
      const additions: string[] = [];
      const results: VinOcrDisplayResult[] = [];

      for (const file of files) {
        try {
          const result = await recognizeStockInVinFromImage(file);
          const normalizedVin = result.normalized_vin;
          if (result.can_apply && normalizedVin) {
            if (seenFrameNumbers.has(normalizedVin)) {
              results.push({
                ...result,
                can_apply: false,
                needs_review: true,
                warnings: [...result.warnings, "当前输入框已包含该车架号"],
                file_name: file.name,
              });
              continue;
            }
            seenFrameNumbers.add(normalizedVin);
            additions.push(normalizedVin);
          }
          results.push({ ...result, file_name: file.name });
        } catch (error) {
          results.push({
            provider: "aliyun_ocr",
            request_id: null,
            raw_vin: null,
            normalized_vin: null,
            confidence: null,
            is_duplicate: false,
            duplicate_order_no: null,
          can_apply: false,
          needs_review: true,
          warnings: [error instanceof Error ? error.message : "车架号识别失败"],
          assistant_result: null,
          file_name: file.name,
        });
      }
      }

      if (additions.length > 0) {
        const nextFrameNumbers = [...existingFrameNumbers, ...additions].join("\n");
        updateRow(targetRowId, (row) => ({
          ...row,
          frame_numbers_text: nextFrameNumbers,
          quantity: String(parseFrameNumbers(nextFrameNumbers).length),
        }));
      }
      setVinOcrResults(results);
    } finally {
      setVinOcrPending(false);
      event.target.value = "";
    }
  }

  function applyAssistantVinSuggestion(frameNumber: string) {
    const targetRowId = frameEditorRowId;
    if (!targetRowId) return;
    updateRow(targetRowId, (row) => {
      const existingFrameNumbers = parseFrameNumbers(row.frame_numbers_text);
      if (existingFrameNumbers.includes(frameNumber)) return row;
      const nextFrameNumbers = [...existingFrameNumbers, frameNumber].join("\n");
      return {
        ...row,
        frame_numbers_text: nextFrameNumbers,
        quantity: String(parseFrameNumbers(nextFrameNumbers).length),
      };
    });
  }

  function buildPayload(requireComplete: boolean): DialogPayload {
    const errors: string[] = [];
    const cleanedRows = form.items.filter(rowHasContent);

    if (requireComplete && !form.supplier_name.trim()) {
      errors.push("请填写供应商");
    }
    if (requireComplete && !form.handler_name.trim()) {
      errors.push("请填写经办人");
    }
    if (!form.inbound_date) {
      errors.push("请选择入库日期");
    }
    if (requireComplete && cleanedRows.length === 0) {
      errors.push("请至少添加一条商品明细");
    }

    const items: StockInOrderItemInput[] = cleanedRows.map((row, index) => {
      const vehicle = vehicleMap[row.vehicle_id];
      const skuOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
      const requiresFrameTracking = Boolean(vehicle?.requires_frame_tracking);
      if (!row.product_type) {
        errors.push(`第 ${index + 1} 行未选择商品类型`);
      }
      if (!row.vehicle_id) {
        errors.push(`第 ${index + 1} 行未选择商品`);
      }
      if (skuOptions.some((item) => item.color) && !row.sku_id) {
        errors.push(`第 ${index + 1} 行未选择规格/款式`);
      }
      if (!row.sku_id) {
        errors.push(`第 ${index + 1} 行商品选择不完整`);
      }
      const unitCost = parseMoney(row.unit_cost);
      const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
      const quantity = requiresFrameTracking ? frameNumbers.length : parseQuantity(row.quantity) ?? frameNumbers.length;
      const allowedFrameNumberLengths = getAllowedFrameNumberLengths(vehicle?.vehicle_category);
      if (!Number.isInteger(quantity) || quantity <= 0) {
        errors.push(
          requiresFrameTracking
            ? `第 ${index + 1} 行请录入车架号，数量会自动生成`
            : `第 ${index + 1} 行请填写入库数量`
        );
      }
      if (canViewCost && row.unit_cost.trim() && (unitCost === undefined || unitCost < 0)) {
        errors.push(`第 ${index + 1} 行进价格式不正确`);
      }
      if (canViewCost && canApproveStockIn && requireComplete && !row.unit_cost.trim()) {
        errors.push(`第 ${index + 1} 行审核入库前必须填写进价`);
      }
      if (!requiresFrameTracking && frameNumbers.length > 0) {
        errors.push(`第 ${index + 1} 行当前商品无需录入车架号`);
      }
      if (requireComplete && requiresFrameTracking && frameNumbers.length === 0) {
        errors.push(`第 ${index + 1} 行确认入库前必须录入车架号`);
      }
      if (requiresFrameTracking && allowedFrameNumberLengths?.length) {
        const invalidFrameNo = frameNumbers.find(
          (frameNumber) => !allowedFrameNumberLengths.includes(frameNumber.length)
        );
        if (invalidFrameNo) {
          errors.push(
            `第 ${index + 1} 行车架号长度不正确：${vehicle?.vehicle_category ?? "该车型"}必须为 ${formatFrameNumberLengthLabel(allowedFrameNumberLengths)} 位`
          );
        }
      }
      return {
        sku_id: row.sku_id,
        quantity,
        ...(canViewCost ? { unit_cost: unitCost } : {}),
        frame_numbers: frameNumbers,
      };
    });

    if (!requireComplete && dirty && cleanedRows.length === 0 && !form.supplier_name.trim()) {
      errors.push("请至少填写供应商或商品明细后再保存草稿");
    }

    if (errors.length > 0) {
      throw new Error(errors[0]);
    }

    return {
      inbound_at: toInboundIso(form.inbound_date),
      supplier_name: form.supplier_name.trim() || undefined,
      handler_name: form.handler_name.trim() || undefined,
      warehouse_name: form.warehouse_name.trim() || undefined,
      items,
    };
  }

  async function handleSaveDraft(closeAfter = false) {
    try {
      setValidationError(null);
      const payload = buildPayload(false);
      await onSaveDraft(payload);
      setInitialFingerprint(getFingerprint(form));
      setClosePromptOpen(false);
      if (closeAfter) onClose();
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "草稿保存失败");
    }
  }

  async function handleConfirm() {
    try {
      setValidationError(null);
      const payload = buildPayload(true);
      await onConfirm(payload);
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "确认入库失败");
    }
  }

  async function handleReject() {
    const reason = window.prompt("请输入驳回原因");
    if (!reason?.trim()) {
      setValidationError("驳回原因不能为空");
      return;
    }
    try {
      setValidationError(null);
      await onReject?.(reason.trim());
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "驳回失败");
    }
  }

  function handleAttemptClose() {
    if (isPageMode) {
      handleReset();
      return;
    }
    if (readOnly || !dirty) {
      onClose();
      return;
    }
    setClosePromptOpen(true);
  }

  const summary = form.items.reduce(
    (acc, row) => {
      const vehicle = vehicleMap[row.vehicle_id];
      const quantity = getRowQuantity(row, {
        requiresFrameTracking: Boolean(vehicle?.requires_frame_tracking),
      });
      const unitCost = parseMoney(row.unit_cost) ?? 0;
      if (row.sku_id && Number.isInteger(quantity) && quantity > 0) {
        acc.vehicleTypes += 1;
        acc.quantity += quantity;
        if (canViewCost) acc.amount += quantity * unitCost;
      }
      return acc;
    },
    { vehicleTypes: 0, quantity: 0, amount: 0 }
  );
  const frameEditorRow = frameEditorRowId
    ? form.items.find((item) => item.tempId === frameEditorRowId) ?? null
    : null;
  const frameEditorVehicle = frameEditorRow
    ? vehicleMap[frameEditorRow.vehicle_id] ?? null
    : null;
  const frameEditorRequiresTracking = Boolean(frameEditorVehicle?.requires_frame_tracking);
  const frameEditorAllowedLengths = getAllowedFrameNumberLengths(frameEditorVehicle?.vehicle_category);
  const frameEditorStats = frameEditorRow
    ? getFrameNumberStats(frameEditorRow.frame_numbers_text, frameEditorAllowedLengths)
    : null;

  const titleText =
    mode === "create"
      ? "新建入库单"
      : mode === "edit" && order?.status === "待审核" && canApproveStockIn
        ? "入库审核"
        : mode === "edit"
          ? "编辑入库单"
          : "入库单详情";
  const resetLabel = readOnly ? "关闭" : isPageMode ? (mode === "edit" ? "放弃填写" : "清空") : "取消";
  const confirmLabel =
    canApproveStockIn && canViewCost && order?.status === "待审核"
      ? "确认入库"
      : canConfirmDirectly && (mode === "create" || order?.status === "草稿")
        ? "确认入库"
        : "提交审核";
  const rejectionReason = order?.status === "已驳回" ? order.reject_reason?.trim() ?? "" : "";

  return (
    <>
      <OrderDialogShell width="wide" height="tall" presentation={presentation} onOverlayClick={handleAttemptClose}>
          <OrderDialogHeader
            title={titleText}
            status={order ? status : undefined}
            statusClassName={cn("pill", getStatusTone(status))}
            onClose={handleAttemptClose}
            showClose={!isPageMode}
            actions={
              readOnly && order ? (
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
              {rejectionReason ? (
                <div
                  role="alert"
                  className="mb-3 flex items-start gap-2 rounded-[6px] px-3 py-2.5 text-[12.5px] leading-relaxed"
                  style={{
                    border: "1px solid var(--color-danger)",
                    backgroundColor: "var(--color-danger-wash)",
                    color: "var(--color-danger)",
                  }}
                >
                  <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-current" />
                  <span>驳回原因：{rejectionReason}</span>
                </div>
              ) : null}

              <OrderDialogInfoSection>
                <div className="grid grid-cols-1 gap-2 md:grid-cols-[150px_240px_180px_220px] md:items-end">
                    <OrderDialogField label="入库日期">
                      <input
                        type="date"
                        value={form.inbound_date}
                        disabled={readOnly}
                        onChange={(e) => updateForm("inbound_date", e.target.value)}
                        className={compactInputClassName(readOnly)}
                      />
                    </OrderDialogField>
                    <OrderDialogField label="供应商">
                      <PortalDropdown
                        value={form.supplier_name}
                        onChange={(value) => updateForm("supplier_name", value)}
                        options={supplierOptions}
                        disabled={readOnly}
                        placeholder="选择供应商"
                        className={compactInputClassName(readOnly)}
                        picker={{
                          title: "选择供应商",
                          searchPlaceholder: "搜索供应商",
                          action:
                            canCreateSupplier && !readOnly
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
                        disabled
                        readOnly
                        className={compactInputClassName(readOnly)}
                      />
                    </OrderDialogField>
                    <OrderDialogField label="仓库">
                      <PortalDropdown
                        value={form.warehouse_name}
                        onChange={(value) => updateForm("warehouse_name", value)}
                        options={warehouseOptions}
                        disabled={readOnly}
                        placeholder="选择仓库"
                        className={compactInputClassName(readOnly)}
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
                title="入库商品明细"
                subtitle={
                  unavailableVehicleCount > 0
                    ? `${unavailableVehicleCount} 个商品缺少 SKU，暂不可选。`
                    : undefined
                }
              >

                <div className="min-h-full overflow-x-auto">
                  <table className="order-line-table w-full min-w-[1180px] table-fixed text-sm">
                    <thead>
                      <tr>
                        <th className="label-caps w-[8%] px-4 py-3 text-left">类型</th>
                        <th className="label-caps w-[11%] px-4 py-3 text-left">品牌</th>
                        <th className="label-caps w-[21%] px-4 py-3 text-left">商品</th>
                        <th className="label-caps w-[13%] px-4 py-3 text-center">规格/款式</th>
                        <th className="label-caps w-[18%] px-4 py-3 text-left">车架号</th>
                        <th className="label-caps w-[8%] px-4 py-3 text-center">数量</th>
                        {canViewCost ? (
                          <>
                            <th className="label-caps w-[10%] px-4 py-3 text-center">进价（元）</th>
                            <th className="label-caps w-[10%] px-4 py-3 text-center">小计（元）</th>
                          </>
                        ) : null}
                        {!readOnly && <th className="label-caps w-[6%] px-4 py-3 text-center">操作</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {form.items.map((row, index) => {
                        const vehicle = vehicleMap[row.vehicle_id];
                        const currentProductOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
                        const product = findProduct(currentProductOptions, row.sku_id);
                        const productOptionsLoading = productLoadingByVehicle[row.vehicle_id] ?? false;
                        const sourceItem = order?.items[index];
                        const unitCost = parseMoney(row.unit_cost) ?? 0;
                        const colorOptions = currentProductOptions.filter((item) => item.color);
                        const colorValue = product?.color ?? row.selected_color ?? sourceItem?.sku_color ?? "";
                        const rowVehicleCategory = vehicle?.vehicle_category ?? sourceItem?.vehicle_category;
                        const allowedFrameNumberLengths = getAllowedFrameNumberLengths(rowVehicleCategory);
                        const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
                        const rowRequiresFrameTracking =
                          vehicle?.requires_frame_tracking ?? sourceItem?.requires_frame_tracking ?? false;
                        const quantity = getRowQuantity(row, {
                          fallbackQuantity: sourceItem?.quantity ?? 0,
                          requiresFrameTracking: rowRequiresFrameTracking,
                        });
                        const lineTotal = Number.isInteger(quantity) && quantity > 0 ? quantity * unitCost : 0;
                        const frameNumberStats = getFrameNumberStats(row.frame_numbers_text, allowedFrameNumberLengths);
                        const colorSelectOptions: DropdownOption[] = colorOptions.map((item) => ({
                          value: item.color ?? "",
                          label: item.color ?? "",
                        }));
                        return (
                          <Fragment key={row.tempId}>
                          <tr
                            className="order-line-row"
                            style={{
                              borderTop: "1px solid var(--color-hairline)",
                              backgroundColor: "var(--color-surface)",
                            }}
                          >
                            <td className="px-4 py-3 align-middle">
                              <PortalDropdown
                                value={row.product_type}
                                onChange={(value) => handleSelectProductType(row.tempId, value)}
                                options={(["整车", "电池", "配件"] as StockInProductType[]).map((item) => ({
                                  value: item,
                                  label: item,
                                }))}
                                placeholder="选择类型"
                                disabled={readOnly}
                                className="order-picker-control order-line-control order-line-control-fill rounded-lg"
                              />
                            </td>
                            <td className="px-4 py-3 align-middle">
                              {readOnly ? (
                                <div className="flex min-h-11 items-center">
                                  <div className="font-medium text-[var(--color-ink)]">{vehicle?.brand ?? sourceItem?.brand ?? "—"}</div>
                                </div>
                              ) : (
                                <div className="flex min-h-11 items-center">
                                  <PortalDropdown
                                    value={row.selected_brand}
                                    onChange={(value) => handleSelectBrand(row.tempId, value)}
                                    options={brandOptions}
                                    placeholder="选择品牌"
                                    className="order-picker-control order-line-control order-line-control-fill rounded-lg"
                                    disabled={!row.product_type}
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
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 align-middle">
                              {readOnly ? (
                                <div className="flex min-h-11 items-center">
                                  <div className="font-medium text-[var(--color-ink)]">{vehicle?.label ?? sourceItem?.vehicle_name ?? "—"}</div>
                                </div>
                              ) : (
                                <div className="flex min-h-11 items-center">
                                  <PortalDropdown
                                    value={row.vehicle_id}
                                    onChange={(value) => handleSelectVehicle(row.tempId, value)}
                                    options={vehicleSelectOptions.filter((item) => {
                                      const optionVehicle = vehicleMap[item.value];
                                      if (row.product_type && optionVehicle?.product_type !== row.product_type) return false;
                                      if (!row.selected_brand) return true;
                                      return optionVehicle?.brand === row.selected_brand;
                                    })}
                                    placeholder="选择入库商品"
                                    className="order-picker-control order-line-control order-line-control-fill rounded-lg"
                                    disabled={!row.selected_brand}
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
                                      searchPlaceholder: "搜索商品、品牌、分类或规格",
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
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 align-middle">
                              {readOnly ? (
                                <div className="flex min-h-11 items-center justify-center text-sm text-[var(--color-ink)]">
                                  {getProductVariantLabel({
                                    product_type: row.product_type || sourceItem?.product_type,
                                    sku_color: sourceItem?.sku_color,
                                    color: colorValue,
                                    battery_spec: vehicle?.battery_spec ?? sourceItem?.battery_spec,
                                    compatible_model: vehicle?.compatible_model,
                                  })}
                                </div>
                              ) : vehicle && vehicle.product_type !== "整车" ? (
                                <div className="order-line-control order-line-control-muted px-3 text-[12.5px] text-[var(--color-ink-muted)]">
                                  {getProductVariantLabel(vehicle)}
                                </div>
                              ) : (
                                <div className="flex min-h-11 items-center justify-center">
                                  <div className="w-full max-w-[156px]">
                                    <PortalDropdown
                                      value={colorValue}
                                      onChange={(value) => handleSelectColor(row.tempId, value)}
                                      options={colorSelectOptions}
                                      placeholder={
                                        productOptionsLoading
                                          ? "加载款式中"
                                          : colorOptions.length > 0
                                            ? "选择规格/款式"
                                            : "无可选款式"
                                      }
                                      className="order-picker-control order-line-control order-line-control-color"
                                      disabled={!vehicle || productOptionsLoading || colorOptions.length === 0}
                                    />
                                  </div>
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 align-middle">
                              {readOnly ? (
                                <div className="flex min-h-11 items-center text-sm text-[var(--color-ink)]">
                                  {sourceItem?.frame_numbers?.length
                                    ? sourceItem.frame_numbers.join("，")
                                    : rowRequiresFrameTracking
                                      ? "未录入"
                                      : "无需录入"}
                                </div>
                              ) : (
                                <div className="flex min-h-11 items-center">
                                  {rowRequiresFrameTracking ? (
                                    <button
                                      type="button"
                                      onClick={() => openFrameEditor(row.tempId)}
                                      className={cn(
                                        "order-picker-control input-ink order-line-control order-line-control-frame text-left",
                                        frameNumberStats.duplicates.size > 0 && "input-ink-error"
                                      )}
                                    >
                                      <div className="flex items-center justify-between gap-3">
                                        <div className="min-w-0">
                                          <div
                                            className="text-[13px]"
                                            style={{
                                              color: frameNumbers.length > 0 ? "var(--color-ink-muted)" : "var(--color-ink-faint)",
                                            }}
                                          >
                                            {frameNumbers.length > 0
                                              ? `${frameNumbers[0]}${frameNumbers.length > 1 ? ` 等 ${frameNumbers.length} 台` : ""}`
                                              : "录入车架号"}
                                          </div>
                                        </div>
                                        <div className="flex shrink-0 items-center gap-2">
                                          {frameNumberStats.duplicates.size > 0 ? (
                                            <span className="pill pill-danger">有重复</span>
                                          ) : null}
                                        </div>
                                      </div>
                                    </button>
                                  ) : (
                                    <div
                                      className="order-line-control order-line-control-frame order-line-control-dashed text-[12.5px]"
                                      style={{
                                        color: "var(--color-ink-faint)",
                                      }}
                                    >
                                      无需车架号
                                    </div>
                                  )}
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 align-middle">
                              <div className="flex min-h-11 items-center justify-center">
                                  {readOnly || rowRequiresFrameTracking ? (
                                    <div
                                      className="order-line-control order-line-control-qty order-line-control-muted justify-center font-mono tabular-nums"
                                      style={{
                                        backgroundColor: "var(--color-ink-wash)",
                                        color: "var(--color-ink)",
                                      }}
                                    >
                                      {quantity > 0
                                        ? formatProcurementQuantity(quantity, {
                                            product_type: row.product_type || sourceItem?.product_type,
                                          })
                                        : rowRequiresFrameTracking
                                          ? "自动"
                                          : "—"}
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
                                      className={cn(
                                        inputClassName(readOnly),
                                        "order-quantity-input order-line-control-qty rounded-lg text-center"
                                      )}
                                      placeholder="数量"
                                    />
                                  )}
                              </div>
                            </td>
                            {canViewCost ? (
                              <>
                                <td className="px-4 py-3 align-middle">
                                  <div className="flex min-h-11 items-center justify-center">
                                      <div className="relative order-line-control-money">
                                        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm font-medium text-[var(--color-ink-faint)]">
                                          ¥
                                        </span>
                                        <input
                                          type="text"
                                          inputMode="decimal"
                                          disabled={readOnly}
                                          value={row.unit_cost}
                                          onChange={(e) =>
                                            updateRow(row.tempId, (current) => ({
                                              ...current,
                                              unit_cost: e.target.value.replace(/[^\d.]/g, ""),
                                            }))
                                          }
                                          className={cn(
                                            inputClassName(readOnly),
                                            "order-money-input h-11 w-full rounded-lg pl-8 pr-3 text-center"
                                          )}
                                          placeholder="输入进价"
                                        />
                                      </div>
                                  </div>
                                </td>
                                <td className="px-4 py-3 text-center align-middle">
                                  <div className="flex min-h-11 items-center justify-center">
                                    <div
                                      className="order-line-control order-line-control-money order-line-control-muted justify-center font-mono tabular-nums"
                                      style={{
                                        backgroundColor: "var(--color-ink-wash)",
                                        color: "var(--color-ink)",
                                        fontSize: "15px",
                                      }}
                                    >
                                      ¥{formatPrice(lineTotal)}
                                    </div>
                                  </div>
                                </td>
                              </>
                            ) : null}
                            {!readOnly && (
                              <td className="px-4 py-3 text-center align-middle">
                                <div className="flex min-h-11 items-center justify-center">
                                    <button
                                      onClick={() => removeRow(row.tempId)}
                                      className="order-line-remove-button"
                                    >
                                      <Trash2 size={16} />
                                    </button>
                                </div>
                              </td>
                            )}
                          </tr>
                          {!readOnly && row.tempId === form.items[form.items.length - 1]?.tempId ? (
                            <tr>
                              <td colSpan={canViewCost ? 9 : 7} className="px-4 pb-3 pt-0 text-center">
                                <button
                                  type="button"
                                  onClick={addRow}
                                  className="order-line-add-button"
                                  aria-label="新增一行入库商品明细"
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
            {validationError && (
              <div
                className="mb-4 flex items-start gap-2 px-4 py-3 text-[13px]"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-danger)",
                  backgroundColor: "var(--color-danger-wash)",
                  color: "var(--color-danger)",
                }}
              >
                <AlertCircle size={15} className="mt-0.5 flex-shrink-0" />
                <span>{validationError}</span>
              </div>
            )}

            <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <OrderDialogSummary>
                <div className="flex flex-wrap items-center gap-5 tabular-nums">
                  <span>商品数<span className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>{summary.vehicleTypes}</span></span>
                  <span>总数量<span className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>{summary.quantity}</span></span>
                  {canViewCost ? (
                    <span>合计金额<span className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>¥{formatPrice(summary.amount)}</span></span>
                  ) : null}
                </div>
              </OrderDialogSummary>

              <div className="flex flex-wrap justify-end gap-3">
                <button onClick={handleAttemptClose} className="btn-outline">
                  {resetLabel}
                </button>
                {!readOnly && (
                  order?.status === "待审核" && canApproveStockIn && onReject ? (
                    <button
                      onClick={() => void handleReject()}
                      disabled={busy}
                      className="btn-outline disabled:opacity-60"
                      style={{ color: "var(--color-danger)", borderColor: "var(--color-danger)" }}
                    >
                      驳回
                    </button>
                  ) : null
                )}
                {!readOnly && (
                  <button
                    onClick={() => void handleSaveDraft()}
                    disabled={busy}
                    className="btn-outline disabled:opacity-60"
                  >
                    {busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                    保存草稿
                  </button>
                )}
                {!readOnly && (
                  <button
                    onClick={() => void handleConfirm()}
                    disabled={busy}
                    className="btn-ink disabled:opacity-60"
                  >
                    {busy ? <Loader2 size={14} className="animate-spin" /> : null}
                    {confirmLabel}
                  </button>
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

      {closePromptOpen && !readOnly && (
        <div className="fixed inset-0 z-[60] overflow-y-auto px-4 py-6">
          <div
            className="absolute inset-0 backdrop-blur-sm"
            style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
            onClick={() => setClosePromptOpen(false)}
          />
          <div className="relative flex min-h-full items-center justify-center">
          <div
            className="card-editorial relative w-full max-w-md p-7 animate-fade-in-up"
            style={{ borderRadius: "var(--radius-2xl)" }}
          >
            <div
              className="mx-auto mb-4 flex h-11 w-11 items-center justify-center"
              style={{
                borderRadius: "var(--radius-md)",
                backgroundColor: "var(--color-accent-wash)",
                color: "var(--color-accent)",
              }}
            >
              <Save size={20} />
            </div>
            <h4 className="text-center font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              当前表单尚未保存
            </h4>
            <p className="mt-2 text-center text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
              可保存草稿、返回编辑或放弃修改。
            </p>
            <div className="mt-6 grid gap-2.5">
              <button
                onClick={() => void handleSaveDraft(true)}
                disabled={busy}
                className="btn-ink justify-center disabled:opacity-60"
              >
                保存草稿
              </button>
              <button onClick={() => setClosePromptOpen(false)} className="btn-outline justify-center">
                继续编辑
              </button>
              <button
                onClick={onClose}
                className="btn-outline justify-center"
                style={{ color: "var(--color-danger)", borderColor: "var(--color-danger)" }}
              >
                不保存并关闭
              </button>
            </div>
          </div>
          </div>
        </div>
      )}

      {frameEditorRow && frameEditorRequiresTracking && !readOnly && (
        <div className="fixed inset-0 z-[70] overflow-y-auto px-4 py-6">
          <div
            className="absolute inset-0 backdrop-blur-sm"
            style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
            onClick={() => setFrameEditorRowId(null)}
          />
          <div className="relative flex min-h-full items-center justify-center">
          <div
            className="card-editorial relative w-full max-w-3xl p-6 animate-fade-in-up"
            style={{ borderRadius: "var(--radius-2xl)" }}
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h4 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                  批量录入车架号
                </h4>
                <p className="mt-1 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
                  一行一个，逗号也可分隔。
                </p>
              </div>
              <div className="flex items-center gap-2">
                <input
                  ref={frameOcrInputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp,image/bmp,image/gif,image/tiff"
                  multiple
                  className="hidden"
                  onChange={(event) => void handleVinOcrFiles(event)}
                />
                <button
                  type="button"
                  onClick={() => frameOcrInputRef.current?.click()}
                  disabled={vinOcrPending}
                  className="btn-outline disabled:opacity-60"
                >
                  {vinOcrPending ? <Loader2 size={14} className="animate-spin" /> : <Camera size={14} />}
                  识别照片
                </button>
                <button
                  type="button"
                  onClick={() => setFrameEditorRowId(null)}
                  className="btn-ghost p-2"
                  style={{ color: "var(--color-ink-muted)" }}
                  aria-label="关闭"
                >
                  <X size={16} />
                </button>
              </div>
            </div>

            <div className="mt-5 grid gap-5 lg:grid-cols-[minmax(0,1fr)_240px]">
              <div className="space-y-3">
                <textarea
                  value={frameEditorRow.frame_numbers_text}
                  onChange={(e) =>
                    updateRow(frameEditorRow.tempId, (current) => {
                      const normalizedText = normalizeFrameNumbersInput(e.target.value);
                      const count = parseFrameNumbers(normalizedText).length;
                      return {
                        ...current,
                        frame_numbers_text: normalizedText,
                        quantity: count > 0 ? String(count) : "",
                      };
                    })
                  }
                  rows={12}
                  placeholder={
                    frameEditorAllowedLengths?.length
                      ? `每行一个车架号，需为 ${formatFrameNumberLengthLabel(frameEditorAllowedLengths)} 位`
                      : "每行一个车架号，也可用逗号分隔"
                  }
                  className="input-ink w-full resize-y font-mono"
                  style={{ height: "auto", padding: "12px" }}
                />
              </div>

              <div className="space-y-3">
                <div
                  className="p-4"
                  style={{
                    borderRadius: "var(--radius-md)",
                    border: "1px solid var(--color-hairline)",
                    backgroundColor: "var(--color-surface-muted)",
                  }}
                >
                  <div className="space-y-3 text-[13px]">
                    <div className="flex items-center justify-between">
                      <span className="label-caps">已录入</span>
                      <span className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                        {frameEditorStats?.count ?? 0} 个
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="label-caps">重复</span>
                      <span
                        className="font-mono tabular-nums"
                        style={{
                          color:
                            (frameEditorStats?.duplicates.size ?? 0) > 0 ? "var(--color-danger)" : "var(--color-ink)",
                        }}
                      >
                        {frameEditorStats?.duplicates.size ?? 0} 个
                      </span>
                    </div>
                    {frameEditorAllowedLengths?.length ? (
                      <div className="flex items-center justify-between">
                        <span className="label-caps">长度错误</span>
                        <span
                          className="font-mono tabular-nums"
                          style={{
                            color:
                              (frameEditorStats?.invalidLengthCount ?? 0) > 0
                                ? "var(--color-danger)"
                                : "var(--color-ink)",
                          }}
                        >
                          {frameEditorStats?.invalidLengthCount ?? 0} 个
                        </span>
                      </div>
                    ) : null}
                  </div>
                </div>

                {(frameEditorStats?.duplicates.size ?? 0) > 0 && (
                  <div
                    className="px-3 py-3 text-[11.5px]"
                    style={{
                      borderRadius: "var(--radius-md)",
                      border: "1px solid var(--color-danger)",
                      backgroundColor: "var(--color-danger-wash)",
                      color: "var(--color-danger)",
                    }}
                  >
                    重复车架号：{Array.from(frameEditorStats?.duplicates ?? []).join("，")}
                  </div>
                )}

                {vinOcrResults.length > 0 && (
                  <div
                    className="p-3"
                    style={{
                      borderRadius: "var(--radius-md)",
                      border: "1px solid var(--color-hairline)",
                      backgroundColor: "var(--color-surface)",
                    }}
                  >
                    <div className="label-caps">识别结果</div>
                    <div className="mt-2 max-h-48 space-y-2 overflow-y-auto pr-1">
                      {vinOcrResults.map((result, resultIndex) => {
                        const assistant = result.assistant_result;
                        const assistantVin = assistant?.normalized_vin ?? null;
                        const assistantAlreadyAdded = assistantVin
                          ? parseFrameNumbers(frameEditorRow.frame_numbers_text).includes(assistantVin)
                          : false;
                        const resultMessage = result.can_apply
                          ? "已加入"
                          : result.duplicate_order_no
                            ? `已存在于 ${result.duplicate_order_no}`
                            : result.warnings.join("；") || "需确认";
                        return (
                          <div
                            key={`${result.file_name}-${resultIndex}`}
                            className="space-y-1 px-2.5 py-2 text-[12px]"
                            style={{
                              borderRadius: "var(--radius-sm)",
                              backgroundColor: result.can_apply
                                ? "var(--color-success-wash)"
                                : "var(--color-danger-wash)",
                              color: result.can_apply ? "var(--color-ink)" : "var(--color-danger)",
                            }}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate" title={result.file_name}>
                                {result.file_name}
                              </span>
                              <span className="shrink-0 font-medium">{result.can_apply ? "可用" : "复核"}</span>
                            </div>
                            <div className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                              {result.normalized_vin ?? "未识别"}
                            </div>
                            <div>{resultMessage}</div>
                            {assistant ? (
                              <div
                                className="mt-2 space-y-1 border-t pt-2"
                                style={{ borderColor: "var(--color-hairline)" }}
                              >
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-medium" style={{ color: "var(--color-ink)" }}>
                                    AI复核
                                  </span>
                                  <span>{assistant.can_apply ? "可采用" : "需人工确认"}</span>
                                </div>
                                <div className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                                  {assistantVin ?? "未给出建议"}
                                </div>
                                {assistant.warnings.length > 0 ? <div>{assistant.warnings.join("；")}</div> : null}
                                {assistant.can_apply && assistantVin ? (
                                  <button
                                    type="button"
                                    onClick={() => applyAssistantVinSuggestion(assistantVin)}
                                    disabled={assistantAlreadyAdded}
                                    className="btn-outline mt-1 h-7 px-2 text-[11px] disabled:opacity-60"
                                  >
                                    {assistantAlreadyAdded ? "已采用" : "采用AI建议"}
                                  </button>
                                ) : null}
                              </div>
                            ) : null}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button type="button" onClick={() => setFrameEditorRowId(null)} className="btn-ink">
                完成
              </button>
            </div>
          </div>
          </div>
        </div>
      )}
    </>
  );
}

function inputClassName(disabled: boolean) {
  return cn("input-ink order-line-control order-line-control-fill", disabled && "cursor-default opacity-70");
}

function compactInputClassName(disabled: boolean) {
  return cn("input-ink order-line-control order-line-control-fill", disabled && "cursor-default opacity-70");
}
