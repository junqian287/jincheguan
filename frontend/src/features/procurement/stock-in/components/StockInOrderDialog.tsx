"use client";

import { useQueries } from "@tanstack/react-query";
import { Fragment, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, FileDown, FileImage, FileText, Loader2, Plus, Printer, Save, Trash2, Upload, X } from "lucide-react";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import {
  OrderDialogBody,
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
import { fetchStockInProductOptions } from "@/features/procurement/stock-in/api/stock-in";
import {
  STOCK_IN_PRODUCT_OPTIONS_KEY,
  useStockInVehicleOptions,
} from "@/features/procurement/stock-in/hooks/useStockInOrders";
import {
  buildVehicleOptionsFromProducts,
  mergeVehicleOptions,
} from "@/shared/lib/vehicle-option-utils";
import { useBrands } from "@/features/catalog/inventory/hooks/useVehicles";
import { uploadAttachment } from "@/shared/storage/api/upload";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { applyCurrentHandlerName } from "@/shared/orders/handlerName";
import { cn, formatPrice } from "@/shared/lib/utils";
import type {
  StockInAttachment,
  StockInMeta,
  StockInOrderDetail,
  StockInOrderItemInput,
  StockInOrderStatus,
  StockInProductOption,
  StockInVehicleOption,
} from "@/features/procurement/stock-in/types/stock-in";

type DialogMode = "create" | "edit" | "view";

interface DraftRow {
  tempId: string;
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
  remark: string;
  attachments: StockInAttachment[];
  items: DraftRow[];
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
  onPrint?: () => void;
  onExport?: () => void;
}

export interface DialogPayload {
  inbound_at?: string;
  supplier_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  attachments?: StockInAttachment[];
  items: StockInOrderItemInput[];
}

const DEFAULT_HANDLER = "";
const INITIAL_REMARK_HEIGHT = 112;

function makeRow(overrides?: Partial<DraftRow>): DraftRow {
  return {
    tempId: Math.random().toString(36).slice(2, 10),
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

function normalizeRemarkText(value: unknown) {
  return typeof value === "string" ? value : "";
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

function requiresFrameNumberTracking(vehicleCategory: string | null | undefined) {
  return vehicleCategory === "三轮车" || vehicleCategory === "两轮车";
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
      remark: "",
      attachments: [],
      items: [makeRow()],
    };
  }

  return {
    inbound_date: toInputDate(order.inbound_at),
    supplier_name: order.supplier_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(order.warehouse_name, meta?.warehouses),
    remark: normalizeRemarkText(order.remark),
    attachments: order.attachments ?? [],
    items:
      order.items.length > 0
        ? order.items.map((item) =>
            makeRow({
              selected_brand: item.brand,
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

function getFingerprint(form: FormState) {
  return JSON.stringify({
    inbound_date: form.inbound_date,
    supplier_name: form.supplier_name.trim(),
    handler_name: form.handler_name.trim(),
    warehouse_name: form.warehouse_name.trim(),
    remark: normalizeRemarkText(form.remark).trim(),
    attachments: form.attachments,
    items: form.items.map((row) => ({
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
  onPrint,
  onExport,
}: StockInOrderDialogProps) {
  const { user } = useAuth();
  const currentHandlerName = user?.real_name?.trim() || meta?.handlers[0] || DEFAULT_HANDLER;
  const readOnly = mode === "view";
  const isPageMode = presentation === "page";
  const handleReset = onReset ?? onClose;
  const currentHandlerNameRef = useRef(currentHandlerName);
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
  const [attachmentsUploading, setAttachmentsUploading] = useState(false);
  const [attachmentsDragActive, setAttachmentsDragActive] = useState(false);
  const [frameEditorRowId, setFrameEditorRowId] = useState<string | null>(null);
  const [vehicleQuery, setVehicleQuery] = useState("");
  const [vehiclePickerBrand, setVehiclePickerBrand] = useState("");
  const [vehicleOptionCache, setVehicleOptionCache] = useState<
    Record<string, StockInVehicleOption>
  >({});
  const attachmentInputRef = useRef<HTMLInputElement>(null);
  const remarkTextareaRef = useRef<HTMLTextAreaElement>(null);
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

  useEffect(() => {
    const textarea = remarkTextareaRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.max(textarea.scrollHeight, INITIAL_REMARK_HEIGHT)}px`;
  }, [form.remark, open]);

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
          vehicle_category: product.vehicle_category,
          vehicle_type: product.vehicle_type,
          battery_spec: product.battery_spec,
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
          vehicle_category: product.vehicle_category,
          vehicle_type: product.vehicle_type,
          battery_spec: product.battery_spec,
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
    searchText: `${item.brand} ${item.model_name} ${item.vehicle_category} ${item.vehicle_type ?? ""} ${item.battery_spec ?? ""}`,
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
    const nextRequiresFrameTracking = requiresFrameNumberTracking(vehicle.vehicle_category);

    updateRow(tempId, (row) => ({
      ...row,
      selected_brand: vehicle.brand,
      vehicle_id: vehicleId,
      selected_color: colorOptions.length > 0 ? "" : noColorSku?.color ?? "",
      sku_id: colorOptions.length > 0 ? "" : noColorSku?.sku_id ?? "",
      quantity: nextRequiresFrameTracking ? "" : row.quantity,
      unit_cost:
        row.unit_cost || !vehicle.default_unit_cost ? row.unit_cost : vehicle.default_unit_cost,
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

  function removeAttachment(objectKey: string) {
    setForm((prev) => ({
      ...prev,
      attachments: prev.attachments.filter((item) => item.object_key !== objectKey),
    }));
  }

  function openFrameEditor(tempId: string) {
    const vehicleId = form.items.find((row) => row.tempId === tempId)?.vehicle_id;
    const vehicle = vehicleId ? vehicleMap[vehicleId] : undefined;
    if (!requiresFrameNumberTracking(vehicle?.vehicle_category)) return;
    updateRow(tempId, (row) => ({
      ...row,
      frame_numbers_text: formatFrameNumbersForEditor(row.frame_numbers_text),
    }));
    setFrameEditorRowId(tempId);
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
      const requiresFrameTracking = requiresFrameNumberTracking(vehicle?.vehicle_category);
      if (!row.vehicle_id) {
        errors.push(`第 ${index + 1} 行未选择商品`);
      }
      if (skuOptions.some((item) => item.color) && !row.sku_id) {
        errors.push(`第 ${index + 1} 行未选择颜色`);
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
      if (row.unit_cost.trim() && (unitCost === undefined || unitCost < 0)) {
        errors.push(`第 ${index + 1} 行进价格式不正确`);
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
        unit_cost: unitCost,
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
      remark: normalizeRemarkText(form.remark).trim() || undefined,
      attachments: form.attachments,
      items,
    };
  }

  async function uploadAttachments(files: File[]) {
    if (files.length === 0) return;

    try {
      setAttachmentsUploading(true);
      setValidationError(null);

      const uploadedAttachments: StockInAttachment[] = [];
      for (const file of files) {
        const { object_key, access_url } = await uploadAttachment(file, "stock_in_attachment");
        uploadedAttachments.push({
          object_key,
          access_url,
          file_name: file.name,
          content_type: file.type || "application/octet-stream",
          file_size: file.size,
        });
      }

      setForm((prev) => ({
        ...prev,
        attachments: [...prev.attachments, ...uploadedAttachments],
      }));
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "附件上传失败");
    } finally {
      setAttachmentsUploading(false);
      setAttachmentsDragActive(false);
      if (attachmentInputRef.current) {
        attachmentInputRef.current.value = "";
      }
    }
  }

  async function handleAttachmentSelect(e: React.ChangeEvent<HTMLInputElement>) {
    await uploadAttachments(Array.from(e.target.files ?? []));
  }

  function handleAttachmentDragOver(e: React.DragEvent<HTMLDivElement>) {
    if (readOnly || attachmentsUploading) return;
    e.preventDefault();
    setAttachmentsDragActive(true);
  }

  function handleAttachmentDragLeave(e: React.DragEvent<HTMLDivElement>) {
    if (readOnly) return;
    if (e.currentTarget.contains(e.relatedTarget as Node | null)) return;
    setAttachmentsDragActive(false);
  }

  async function handleAttachmentDrop(e: React.DragEvent<HTMLDivElement>) {
    if (readOnly || attachmentsUploading) return;
    e.preventDefault();
    await uploadAttachments(Array.from(e.dataTransfer.files ?? []));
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
        requiresFrameTracking: requiresFrameNumberTracking(vehicle?.vehicle_category),
      });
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
  const frameEditorRow = frameEditorRowId
    ? form.items.find((item) => item.tempId === frameEditorRowId) ?? null
    : null;
  const frameEditorVehicle = frameEditorRow
    ? vehicleMap[frameEditorRow.vehicle_id] ?? null
    : null;
  const frameEditorRequiresTracking = requiresFrameNumberTracking(frameEditorVehicle?.vehicle_category);
  const frameEditorAllowedLengths = getAllowedFrameNumberLengths(frameEditorVehicle?.vehicle_category);
  const frameEditorStats = frameEditorRow
    ? getFrameNumberStats(frameEditorRow.frame_numbers_text, frameEditorAllowedLengths)
    : null;

  const titleText = mode === "create" ? "新建入库单" : mode === "edit" ? "编辑入库单" : "入库单详情";
  const resetLabel = readOnly ? "关闭" : isPageMode ? (mode === "edit" ? "放弃填写" : "清空") : "取消";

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
            <div className="space-y-2">
              <OrderDialogInfoSection>
                <div className="flex flex-col gap-2">
                  <div className="grid grid-cols-1 gap-2 md:grid-cols-[150px_240px_180px_auto] md:items-end">
                    <InlineField label="入库日期">
                      <input
                        type="date"
                        value={form.inbound_date}
                        disabled={readOnly}
                        onChange={(e) => updateForm("inbound_date", e.target.value)}
                        className={compactInputClassName(readOnly)}
                      />
                    </InlineField>
                    <InlineField label="供应商">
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
                    </InlineField>
                    <InlineField label="经办人">
                      <input
                        value={form.handler_name}
                        disabled
                        readOnly
                        className={compactInputClassName(readOnly)}
                      />
                    </InlineField>
                    <InlineField label="仓库">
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
                    </InlineField>
                  </div>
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
                  <table className="w-full min-w-[980px] table-fixed text-sm">
                    <thead>
                      <tr
                        className="text-xs uppercase tracking-[0.12em] text-[var(--color-ink-muted)]"
                        style={{ backgroundColor: "hsl(220 14% 96%)" }}
                      >
                        <th className="w-[32%] px-5 py-3 text-left font-medium">商品信息</th>
                        <th className="w-[9%] px-4 py-3 text-center font-medium">颜色</th>
                        <th className="w-[23%] px-4 py-3 text-left font-medium">车架号</th>
                        <th className="w-[8%] px-4 py-3 text-center font-medium">数量</th>
                        <th className="w-[10%] px-4 py-3 text-center font-medium">进价（元）</th>
                        <th className="w-[12%] px-4 py-3 text-center font-medium">小计（元）</th>
                        {!readOnly && <th className="w-[6%] px-4 py-3 text-center font-medium">操作</th>}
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
                        const rowRequiresFrameTracking = requiresFrameNumberTracking(rowVehicleCategory);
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
                            className="transition-colors"
                            style={{
                              borderTop: "1px solid var(--color-hairline)",
                              backgroundColor: "var(--color-surface)",
                            }}
                            onMouseEnter={(e) => {
                              e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                            }}
                            onMouseLeave={(e) => {
                              e.currentTarget.style.backgroundColor = "var(--color-surface)";
                            }}
                          >
                            <td className="px-5 py-3 align-middle">
                              {readOnly ? (
                                <div className="flex min-h-[68px] items-center">
                                  <div className="font-medium text-[var(--color-ink)]">{vehicle?.label ?? sourceItem?.vehicle_name ?? "—"}</div>
                                </div>
                              ) : (
                                <div className="flex min-h-[68px] items-center">
                                  <div className="flex w-full max-w-[332px] items-center gap-2">
                                    <PortalDropdown
                                      value={row.selected_brand}
                                      onChange={(value) => handleSelectBrand(row.tempId, value)}
                                      options={brandOptions}
                                      placeholder="品牌"
                                      className="order-line-control order-line-control-brand rounded-lg"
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
                                    <PortalDropdown
                                      value={row.vehicle_id}
                                      onChange={(value) => handleSelectVehicle(row.tempId, value)}
                                      options={vehicleSelectOptions.filter((item) => {
                                        if (!row.selected_brand) return true;
                                        return vehicleMap[item.value]?.brand === row.selected_brand;
                                      })}
                                      placeholder="选择商品"
                                      className="order-line-control order-line-control-fill rounded-lg"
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
                                            header: "分类",
                                            render: (option) => vehicleMap[option.value]?.vehicle_category ?? "—",
                                          },
                                          {
                                            key: "type",
                                            header: "细分",
                                            render: (option) => vehicleMap[option.value]?.vehicle_type ?? "—",
                                          },
                                        ],
                                      }}
                                    />
                                  </div>
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 align-middle">
                              {readOnly ? (
                                <div className="flex min-h-11 items-center justify-center text-sm text-[var(--color-ink)]">
                                  {sourceItem?.sku_color ?? "—"}
                                </div>
                              ) : (
                                <div className="flex min-h-[68px] items-center justify-center">
                                  <div className="w-full max-w-[156px]">
                                    <PortalDropdown
                                      value={colorValue}
                                      onChange={(value) => handleSelectColor(row.tempId, value)}
                                      options={colorSelectOptions}
                                      placeholder={
                                        productOptionsLoading
                                          ? "加载中..."
                                          : colorOptions.length > 0
                                            ? "选择颜色"
                                            : "无颜色"
                                      }
                                      className="order-line-control order-line-control-color"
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
                                <div className="flex min-h-[68px] items-center">
                                  {rowRequiresFrameTracking ? (
                                    <button
                                      type="button"
                                      onClick={() => openFrameEditor(row.tempId)}
                                      className={cn(
                                        "input-ink order-line-control order-line-control-frame text-left",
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
                              <div className="flex min-h-[68px] items-center justify-center">
                                  {readOnly || rowRequiresFrameTracking ? (
                                    <div
                                      className="order-line-control order-line-control-qty order-line-control-muted justify-center font-mono tabular-nums"
                                      style={{
                                        backgroundColor: "var(--color-ink-wash)",
                                        color: "var(--color-ink)",
                                      }}
                                    >
                                      {quantity > 0 ? `${quantity} 台` : rowRequiresFrameTracking ? "自动" : "—"}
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
                                        "order-line-control-qty rounded-lg text-center font-medium"
                                      )}
                                      placeholder={frameNumbers.length > 0 ? String(frameNumbers.length) : "数量"}
                                    />
                                  )}
                              </div>
                            </td>
                            <td className="px-4 py-3 align-middle">
                              <div className="flex min-h-[68px] items-center justify-center">
                                  <div className="relative order-line-control-money">
                                    <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm font-medium text-gray-500">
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
                                        "h-11 w-full rounded-lg pl-8 pr-3 text-center font-medium"
                                      )}
                                      placeholder="0"
                                    />
                                  </div>
                              </div>
                            </td>
                            <td className="px-4 py-3 text-center align-middle">
                              <div className="flex min-h-[68px] items-center justify-center">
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
                            {!readOnly && (
                              <td className="px-4 py-3 text-center align-middle">
                                <div className="flex min-h-[68px] items-center justify-center">
                                    <button
                                      onClick={() => removeRow(row.tempId)}
                                      className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-red-500 hover:bg-red-50"
                                    >
                                      <Trash2 size={16} />
                                    </button>
                                </div>
                              </td>
                            )}
                          </tr>
                          {!readOnly && row.tempId === form.items[form.items.length - 1]?.tempId ? (
                            <tr>
                              <td colSpan={7} className="px-4 pb-3 pt-0 text-center">
                                <button
                                  type="button"
                                  onClick={addRow}
                                  className="inline-flex h-8 w-8 items-center justify-center opacity-70 transition-opacity hover:opacity-100"
                                  style={{ color: "var(--color-ink-faint)" }}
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

              <section
                className="px-5 py-4"
                style={{
                  borderRadius: "var(--radius-lg)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface)",
                }}
              >
                <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
                  <div className="flex flex-col gap-3">
                    <div className="flex min-h-10 items-center gap-2">
                      <div
                        className="h-5 w-0.5"
                        style={{ borderRadius: "var(--radius-full)", backgroundColor: "var(--color-ink)" }}
                      />
                      <p className="label-caps">备注</p>
                    </div>
                    <div className="relative">
                      <textarea
                        ref={remarkTextareaRef}
                        value={normalizeRemarkText(form.remark)}
                        disabled={readOnly}
                        onChange={(e) => updateForm("remark", e.target.value.slice(0, 500))}
                        placeholder="补充说明，可选"
                        rows={4}
                        maxLength={500}
                        className={cn(
                          "input-ink w-full min-h-[112px] resize-y py-3 pb-8",
                          readOnly && "cursor-default opacity-60"
                        )}
                      />
                      <div
                        className="pointer-events-none absolute bottom-3 right-3 text-[11px]"
                        style={{ color: "var(--color-ink-faint)" }}
                      >
                        {normalizeRemarkText(form.remark).length}/500
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-col gap-3">
                    <div className="flex min-h-10 items-center justify-between gap-3">
                      <div className="flex items-center gap-2">
                        <div
                          className="h-5 w-0.5"
                          style={{ borderRadius: "var(--radius-full)", backgroundColor: "var(--color-ink)" }}
                        />
                        <p className="label-caps">附件</p>
                      </div>
                      <input
                        ref={attachmentInputRef}
                        type="file"
                        multiple
                        className="hidden"
                        onChange={handleAttachmentSelect}
                      />
                    </div>

                    <div
                      className={cn(
                        "p-3 transition-colors",
                        form.attachments.length === 0 && !readOnly && "cursor-pointer",
                        form.attachments.length === 0 && "flex min-h-[112px] items-center justify-center"
                      )}
                      style={{
                        borderRadius: "var(--radius-md)",
                        border: `1px dashed ${attachmentsDragActive ? "var(--color-ink)" : "var(--color-hairline)"}`,
                        backgroundColor: attachmentsDragActive ? "var(--color-ink-wash)" : "var(--color-surface-muted)",
                      }}
                      onDragOver={handleAttachmentDragOver}
                      onDragLeave={handleAttachmentDragLeave}
                      onDrop={handleAttachmentDrop}
                      onClick={() => {
                        if (readOnly || attachmentsUploading) return;
                        attachmentInputRef.current?.click();
                      }}
                    >
                      {form.attachments.length === 0 ? (
                        <div className="flex max-w-[240px] flex-col items-center text-center">
                          <div
                            className="mb-3 flex h-9 w-9 items-center justify-center"
                            style={{
                              borderRadius: "var(--radius-full)",
                              backgroundColor: "var(--color-surface)",
                              color: "var(--color-ink)",
                              border: "1px solid var(--color-hairline)",
                              boxShadow: "var(--shadow-sm)",
                            }}
                          >
                            {attachmentsUploading ? (
                              <Loader2 size={18} className="animate-spin" />
                            ) : (
                              <Upload size={18} />
                            )}
                          </div>
                          <p className="text-sm font-medium text-[var(--color-ink)]">
                            {readOnly ? "暂无附件" : attachmentsUploading ? "上传中..." : "上传附件"}
                          </p>
                          <p className="mt-1 text-xs leading-5 text-gray-400">
                            {readOnly ? "暂无附件" : "点击或拖放上传附件"}
                          </p>
                        </div>
                      ) : (
                        <div className="space-y-2">
                          {form.attachments.map((attachment) => {
                            const isImage = (attachment.content_type ?? "").startsWith("image/");
                            return (
                              <div
                                key={attachment.object_key}
                                className="flex items-center justify-between gap-3 px-3 py-2"
                                style={{
                                  borderRadius: "var(--radius-md)",
                                  border: "1px solid var(--color-hairline)",
                                  backgroundColor: "var(--color-surface)",
                                }}
                              >
                                <div className="min-w-0 flex items-center gap-2">
                                  {isImage ? (
                                    <FileImage size={14} style={{ color: "var(--color-ink)" }} />
                                  ) : (
                                    <FileText size={14} style={{ color: "var(--color-ink-muted)" }} />
                                  )}
                                  <div className="min-w-0">
                                    <a
                                      href={attachment.access_url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="block truncate text-[13px] hover:underline"
                                      style={{ color: "var(--color-ink)" }}
                                    >
                                      {attachment.file_name}
                                    </a>
                                    <p className="text-[11px]" style={{ color: "var(--color-ink-faint)" }}>
                                      {attachment.file_size ? `${Math.max(1, Math.round(attachment.file_size / 1024))} KB` : "附件"}
                                    </p>
                                  </div>
                                </div>
                                {!readOnly && (
                                  <button
                                    type="button"
                                    onClick={() => removeAttachment(attachment.object_key)}
                                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-red-500 hover:bg-red-50"
                                  >
                                    <Trash2 size={14} />
                                  </button>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </section>
            </div>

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
                  <span>合计金额<span className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>¥{formatPrice(summary.amount)}</span></span>
                </div>
              </OrderDialogSummary>

              <div className="flex flex-wrap justify-end gap-3">
                <button onClick={handleAttemptClose} className="btn-outline">
                  {resetLabel}
                </button>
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
                    确认入库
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
                      ? `车架号，每台 ${formatFrameNumberLengthLabel(frameEditorAllowedLengths)} 位`
                      : "车架号，一行一个或逗号分隔"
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

function InlineField({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1">
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}

function inputClassName(disabled: boolean) {
  return cn("input-ink order-line-control order-line-control-fill", disabled && "cursor-default opacity-70");
}

function compactInputClassName(disabled: boolean) {
  return cn("input-ink order-line-control order-line-control-fill", disabled && "cursor-default opacity-70");
}
