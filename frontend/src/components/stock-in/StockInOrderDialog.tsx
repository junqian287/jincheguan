"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, FileImage, FileText, Loader2, Plus, Save, Trash2, Upload, X } from "lucide-react";
import {
  PortalDropdown,
  type PortalDropdownOption as DropdownOption,
} from "@/components/ui/PortalDropdown";
import { cn, formatPrice } from "@/lib/utils";
import { getPresignedUrl, uploadImageToS3 } from "@/lib/api/vehicles";
import type {
  StockInAttachment,
  StockInMeta,
  StockInOrderDetail,
  StockInOrderItemInput,
  StockInOrderStatus,
  StockInProductOption,
} from "@/types/stock-in";

type DialogMode = "create" | "edit" | "view";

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
  onClose: () => void;
  onSaveDraft: (payload: DialogPayload) => Promise<StockInOrderDetail>;
  onConfirm: (payload: DialogPayload) => Promise<StockInOrderDetail>;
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

const DEFAULT_HANDLER = "陈学文";
const INITIAL_REMARK_HEIGHT = 112;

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

function getExpectedFrameNumberLength(vehicleCategory: string | null | undefined) {
  if (vehicleCategory === "三轮车") return 17;
  if (vehicleCategory === "两轮车") return 15;
  return null;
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

function getFrameNumberStats(value: string, expectedLength: number | null) {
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

  const invalidLengthCount = expectedLength
    ? frameNumbers.filter((frameNumber) => frameNumber.length !== expectedLength).length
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

function getRowQuantity(row: DraftRow, fallbackQuantity = 0) {
  const manualQuantity = parseQuantity(row.quantity);
  if (manualQuantity) return manualQuantity;
  const frameCount = parseFrameNumbers(row.frame_numbers_text).length;
  if (frameCount > 0) return frameCount;
  return fallbackQuantity;
}

function mapOrderToForm(order: StockInOrderDetail | null, meta: StockInMeta | undefined): FormState {
  if (!order) {
    return {
      inbound_date: todayString(),
      supplier_name: "",
      handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
      warehouse_name: meta?.warehouses[0] ?? "主仓库",
      remark: "",
      attachments: [],
      items: [makeRow()],
    };
  }

  return {
    inbound_date: toInputDate(order.inbound_at),
    supplier_name: order.supplier_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: order.warehouse_name || meta?.warehouses[0] || "主仓库",
    remark: normalizeRemarkText(order.remark),
    attachments: order.attachments ?? [],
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

function getFingerprint(form: FormState) {
  return JSON.stringify({
    inbound_date: form.inbound_date,
    supplier_name: form.supplier_name.trim(),
    handler_name: form.handler_name.trim(),
    warehouse_name: form.warehouse_name.trim(),
    remark: normalizeRemarkText(form.remark).trim(),
    attachments: form.attachments,
    items: form.items.map((row) => ({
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

function groupProductsByVehicle(products: StockInProductOption[]) {
  const map = new Map<
    string,
    {
      vehicle_id: string;
      label: string;
      brand: string;
      model_name: string;
      vehicle_category: string;
      vehicle_type: string | null;
      battery_spec: string | null;
      default_unit_cost: string | null;
      available: boolean;
      unavailable_reason: string | null;
      skus: StockInProductOption[];
    }
  >();

  for (const item of products) {
    const existing = map.get(item.vehicle_id);
    if (existing) {
      existing.skus.push(item);
      existing.available = existing.available || item.available !== false;
      continue;
    }
    map.set(item.vehicle_id, {
      vehicle_id: item.vehicle_id,
      label: item.model_name,
      brand: item.brand,
      model_name: item.model_name,
      vehicle_category: item.vehicle_category,
      vehicle_type: item.vehicle_type,
      battery_spec: item.battery_spec,
      default_unit_cost: item.default_unit_cost,
      available: item.available !== false,
      unavailable_reason: item.unavailable_reason ?? null,
      skus: [item],
    });
  }

  return Array.from(map.values());
}

function getStatusTone(status: StockInOrderStatus) {
  if (status === "已入库") return "bg-green-50 text-green-700 border-green-200";
  if (status === "已作废") return "bg-red-50 text-red-600 border-red-200";
  return "bg-gray-100 text-gray-600 border-gray-200";
}

export function StockInOrderDialog({
  open,
  mode,
  order,
  meta,
  busy,
  onClose,
  onSaveDraft,
  onConfirm,
}: StockInOrderDialogProps) {
  const readOnly = mode === "view";
  const [form, setForm] = useState<FormState>(() => mapOrderToForm(order, meta));
  const [initialFingerprint, setInitialFingerprint] = useState(() =>
    getFingerprint(mapOrderToForm(order, meta))
  );
  const [validationError, setValidationError] = useState<string | null>(null);
  const [closePromptOpen, setClosePromptOpen] = useState(false);
  const [attachmentsUploading, setAttachmentsUploading] = useState(false);
  const [attachmentsDragActive, setAttachmentsDragActive] = useState(false);
  const [frameEditorRowId, setFrameEditorRowId] = useState<string | null>(null);
  const attachmentInputRef = useRef<HTMLInputElement>(null);
  const remarkTextareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!open) return;
    const next = mapOrderToForm(order, meta);
    setForm(next);
    setInitialFingerprint(getFingerprint(next));
    setValidationError(null);
    setClosePromptOpen(false);
  }, [open, order, meta]);

  useEffect(() => {
    const textarea = remarkTextareaRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.max(textarea.scrollHeight, INITIAL_REMARK_HEIGHT)}px`;
  }, [form.remark, open]);

  if (!open) return null;

  const products = meta?.product_options ?? [];
  const vehicleOptions = groupProductsByVehicle(products);
  const unavailableProductCount = products.filter((item) => item.available === false).length;
  const vehicleSelectOptions: DropdownOption[] = vehicleOptions.map((item) => ({
    value: item.vehicle_id,
    label: `${item.label}${item.available === false ? "（未配置 SKU）" : ""}`,
    disabled: item.available === false,
  }));
  const status = order?.status ?? "草稿";
  const dirty = getFingerprint(form) !== initialFingerprint;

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
    const vehicle = vehicleOptions.find((item) => item.vehicle_id === vehicleId);
    if (!vehicle || vehicle.available === false) return;

    const colorOptions = vehicle.skus.filter((item) => item.available !== false && item.color);
    const noColorSku = vehicle.skus.find((item) => item.available !== false && !item.color);

    updateRow(tempId, (row) => ({
      ...row,
      vehicle_id: vehicleId,
      selected_color: colorOptions.length > 0 ? "" : noColorSku?.color ?? "",
      sku_id: colorOptions.length > 0 ? "" : noColorSku?.sku_id ?? "",
      unit_cost:
        row.unit_cost || !vehicle.default_unit_cost ? row.unit_cost : vehicle.default_unit_cost,
    }));
  }

  function handleSelectColor(tempId: string, color: string) {
    updateRow(tempId, (row) => {
      const vehicle = vehicleOptions.find((item) => item.vehicle_id === row.vehicle_id);
      const matchedSku = vehicle?.skus.find(
        (item) => item.available !== false && (item.color ?? "") === color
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
      const vehicle = vehicleOptions.find((item) => item.vehicle_id === row.vehicle_id);
      if (!row.vehicle_id) {
        errors.push(`第 ${index + 1} 行未选择车型`);
      }
      if (vehicle && vehicle.skus.some((item) => item.available !== false && item.color) && !row.sku_id) {
        errors.push(`第 ${index + 1} 行未选择颜色`);
      }
      if (!row.sku_id) {
        errors.push(`第 ${index + 1} 行商品选择不完整`);
      }
      const unitCost = parseMoney(row.unit_cost);
      const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
      const quantity = parseQuantity(row.quantity) ?? frameNumbers.length;
      const expectedFrameNumberLength = getExpectedFrameNumberLength(vehicle?.vehicle_category);
      if (!Number.isInteger(quantity) || quantity <= 0) {
        errors.push(`第 ${index + 1} 行请填写入库数量`);
      }
      if (row.unit_cost.trim() && (unitCost === undefined || unitCost < 0)) {
        errors.push(`第 ${index + 1} 行进价格式不正确`);
      }
      if (requireComplete && frameNumbers.length === 0) {
        errors.push(`第 ${index + 1} 行确认入库前必须录入车架号`);
      }
      if (!requireComplete && frameNumbers.length > quantity) {
        errors.push(`第 ${index + 1} 行车架号数量不能超过入库数量`);
      }
      if (requireComplete && frameNumbers.length !== quantity) {
        errors.push(`第 ${index + 1} 行车架号数量需与入库数量一致`);
      }
      if (expectedFrameNumberLength) {
        const invalidFrameNo = frameNumbers.find((frameNumber) => frameNumber.length !== expectedFrameNumberLength);
        if (invalidFrameNo) {
          errors.push(
            `第 ${index + 1} 行车架号长度不正确：${vehicle?.vehicle_category ?? "该车型"}必须为 ${expectedFrameNumberLength} 位`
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
        const { upload_url, object_key, public_url } = await getPresignedUrl(
          file.name,
          file.type || "application/octet-stream"
        );
        await uploadImageToS3(upload_url, file);
        uploadedAttachments.push({
          object_key,
          public_url,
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
    if (readOnly || !dirty) {
      onClose();
      return;
    }
    setClosePromptOpen(true);
  }

  const summary = form.items.reduce(
    (acc, row) => {
      const quantity = getRowQuantity(row);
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
    ? vehicleOptions.find((item) => item.vehicle_id === frameEditorRow.vehicle_id) ?? null
    : null;
  const frameEditorExpectedLength = getExpectedFrameNumberLength(frameEditorVehicle?.vehicle_category);
  const frameEditorStats = frameEditorRow
    ? getFrameNumberStats(frameEditorRow.frame_numbers_text, frameEditorExpectedLength)
    : null;

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center px-4 py-4">
        <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={handleAttemptClose} />
        <div className="relative flex h-[92vh] w-full max-w-[1320px] flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
          <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
            <div className="min-w-0">
              <div className="flex items-center gap-3">
                <h3 className="text-xl font-semibold text-gray-900">
                  {mode === "create" ? "新建入库单" : mode === "edit" ? "编辑入库单" : "入库单详情"}
                </h3>
                {order && (
                  <span className={cn("rounded-full border px-3 py-1 text-xs font-medium", getStatusTone(status))}>
                    {status}
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs text-gray-500">
                草稿不改库存，确认入库后才正式落库。
              </p>
            </div>
            <button
              onClick={handleAttemptClose}
              className="flex h-9 w-9 items-center justify-center rounded-full text-gray-400 hover:bg-gray-100 hover:text-gray-600"
            >
              <X size={18} />
            </button>
          </div>

          <div className="flex-1 overflow-auto px-6 py-4">
            <div className="space-y-2">
              <section className="rounded-xl border border-gray-100 bg-gray-50/70 px-4 py-3">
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
                        options={(meta?.suppliers ?? []).map((supplier) => ({
                          value: supplier,
                          label: supplier,
                        }))}
                        disabled={readOnly}
                        placeholder="选择供应商"
                        className={compactInputClassName(readOnly)}
                      />
                    </InlineField>
                    <InlineField label="经办人">
                      <input
                        list="stock-in-handlers"
                        value={form.handler_name}
                        disabled={readOnly}
                        onChange={(e) => updateForm("handler_name", e.target.value)}
                        placeholder="输入或选择经办人"
                        className={compactInputClassName(readOnly)}
                      />
                      <datalist id="stock-in-handlers">
                        {meta?.handlers.map((handler) => (
                          <option key={handler} value={handler} />
                        ))}
                      </datalist>
                    </InlineField>
                    <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500 md:justify-end">
                      <span className="rounded-full bg-white px-3 py-1 ring-1 ring-gray-200">
                        仓库：<span className="font-medium text-gray-900">{form.warehouse_name || "主仓库"}</span>
                      </span>
                    </div>
                  </div>
                </div>
              </section>

              <section className="flex min-h-[520px] flex-col overflow-hidden rounded-2xl border border-gray-100 bg-white">
                <div className="flex items-center justify-between border-b border-gray-100 px-5 py-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <div className="h-5 w-1 rounded-full bg-blue-600" />
                      <h4 className="text-base font-semibold text-gray-900">入库商品明细</h4>
                    </div>
                    {unavailableProductCount > 0 && (
                      <p className="mt-1 text-xs text-amber-600">
                        有 {unavailableProductCount} 个车型未配置 SKU，仅展示不可选；请先到车型管理补齐颜色/款式。
                      </p>
                    )}
                  </div>
                  {!readOnly && (
                    <button
                      onClick={addRow}
                      className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-3 text-sm font-medium text-blue-700 hover:bg-blue-100"
                    >
                      <Plus size={14} />
                      添加商品
                    </button>
                  )}
                </div>

                <div className="flex-1 overflow-x-auto overflow-y-auto">
                  <table className="w-full min-w-[980px] table-fixed text-sm">
                    <thead>
                      <tr className="bg-gray-50 text-xs text-gray-500">
                        <th className="w-[30%] px-5 py-3 text-left font-medium">商品信息</th>
                        <th className="w-[10%] px-4 py-3 text-center font-medium">颜色</th>
                        <th className="w-[22%] px-4 py-3 text-left font-medium">车架号</th>
                        <th className="w-[10%] px-4 py-3 text-center font-medium">数量</th>
                        <th className="w-[12%] px-4 py-3 text-center font-medium">进价（元）</th>
                        <th className="w-[12%] px-4 py-3 text-center font-medium">小计（元）</th>
                        {!readOnly && <th className="w-[4%] px-4 py-3 text-center font-medium">操作</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {form.items.map((row, index) => {
                        const product = findProduct(products, row.sku_id);
                        const vehicle = vehicleOptions.find((item) => item.vehicle_id === row.vehicle_id);
                        const sourceItem = order?.items[index];
                        const quantity = getRowQuantity(row, sourceItem?.quantity ?? 0);
                        const unitCost = parseMoney(row.unit_cost) ?? 0;
                        const lineTotal = Number.isInteger(quantity) && quantity > 0 ? quantity * unitCost : 0;
                        const category = vehicle
                          ? `${vehicle.vehicle_category}${vehicle.vehicle_type ? ` · ${vehicle.vehicle_type}` : ""}`
                          : sourceItem
                            ? `${sourceItem.vehicle_category}${sourceItem.vehicle_type ? ` · ${sourceItem.vehicle_type}` : ""}`
                            : "—";
                        const productBrand = vehicle?.brand ?? sourceItem?.brand ?? "—";
                        const batterySpec = vehicle?.battery_spec ?? sourceItem?.battery_spec ?? "—";
                        const colorOptions = vehicle?.skus.filter((item) => item.available !== false && item.color) ?? [];
                        const colorValue = product?.color ?? row.selected_color ?? "";
                        const expectedFrameNumberLength = getExpectedFrameNumberLength(vehicle?.vehicle_category);
                        const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
                        const frameNumberStats = getFrameNumberStats(row.frame_numbers_text, expectedFrameNumberLength);
                        const colorSelectOptions: DropdownOption[] = colorOptions.map((item) => ({
                          value: item.color ?? "",
                          label: item.color ?? "",
                        }));
                        return (
                          <tr key={row.tempId} className="border-t border-gray-100 hover:bg-gray-50/40">
                            <td className="px-5 py-4 align-top">
                              {readOnly ? (
                                <div className="space-y-2">
                                  <div className="font-medium text-gray-900">{vehicle?.label ?? sourceItem?.vehicle_name ?? "—"}</div>
                                  <div className="flex flex-wrap gap-2 text-xs text-gray-500">
                                    <span className="rounded-full bg-gray-100 px-2.5 py-1">品牌 · {productBrand}</span>
                                    <span className="rounded-full bg-gray-100 px-2.5 py-1">{category}</span>
                                    <span className="rounded-full bg-gray-100 px-2.5 py-1">电池 · {batterySpec}</span>
                                  </div>
                                </div>
                              ) : (
                                <div className="grid min-h-[108px] grid-rows-[56px_40px] gap-3">
                                  <div className="flex items-start justify-start">
                                    <PortalDropdown
                                      value={row.vehicle_id}
                                      onChange={(value) => handleSelectVehicle(row.tempId, value)}
                                      options={vehicleSelectOptions}
                                      placeholder="选择车型"
                                      className="w-full max-w-[320px]"
                                    />
                                  </div>
                                  <div className="flex flex-wrap content-start gap-2 text-xs text-gray-500">
                                    <span className="rounded-full bg-gray-100 px-2.5 py-1">品牌 · {productBrand}</span>
                                    <span className="rounded-full bg-gray-100 px-2.5 py-1">{category}</span>
                                    <span className="rounded-full bg-gray-100 px-2.5 py-1">电池 · {batterySpec}</span>
                                  </div>
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-4 align-top">
                              {readOnly ? (
                                <div className="flex min-h-11 items-center justify-center text-sm text-gray-700">
                                  {sourceItem?.sku_color ?? "—"}
                                </div>
                              ) : (
                                <div className="grid min-h-[108px] grid-rows-[56px_40px] gap-3">
                                  <div className="flex items-start justify-center">
                                    <PortalDropdown
                                      value={colorValue}
                                      onChange={(value) => handleSelectColor(row.tempId, value)}
                                      options={colorSelectOptions}
                                      placeholder={colorOptions.length > 0 ? "选择颜色" : "无颜色"}
                                      className="w-full max-w-[140px]"
                                      disabled={!vehicle || colorOptions.length === 0}
                                    />
                                  </div>
                                  <div />
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-4 align-top">
                              {readOnly ? (
                                <div className="flex min-h-11 items-center text-sm text-gray-700">
                                  {sourceItem?.frame_numbers?.length ? sourceItem.frame_numbers.join("，") : "未录入"}
                                </div>
                              ) : (
                                <div className="grid min-h-[108px] grid-rows-[56px_40px] gap-3">
                                  <div className="flex items-start">
                                    <button
                                      type="button"
                                      onClick={() => openFrameEditor(row.tempId)}
                                      className="w-full rounded-xl border border-gray-200 bg-white px-3 py-3 text-left transition-colors hover:border-blue-300 hover:bg-blue-50"
                                    >
                                      <div className="flex items-center justify-between gap-3">
                                        <div className="min-w-0">
                                          <div className="text-sm text-gray-400">
                                            {frameNumbers.length > 0
                                              ? `${frameNumbers[0]}${frameNumbers.length > 1 ? ` 等 ${frameNumbers.length} 台` : ""}`
                                              : expectedFrameNumberLength
                                                ? `支持批量录入，每台 ${expectedFrameNumberLength} 位`
                                                : "支持一行一个或逗号分隔"}
                                          </div>
                                        </div>
                                        <span className="shrink-0 rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700">
                                          查看/编辑
                                        </span>
                                      </div>
                                    </button>
                                  </div>
                                  <div className="flex items-start">
                                    {frameNumbers.length > 0 && (
                                      <div className="flex flex-wrap gap-2 text-xs text-gray-500">
                                        <span className="rounded-full bg-gray-100 px-2.5 py-1">
                                          已录入 {frameNumbers.length} 台
                                        </span>
                                        {frameNumberStats.duplicates.size > 0 && (
                                          <span className="rounded-full bg-red-50 px-2.5 py-1 text-red-600">
                                            有重复车架号
                                          </span>
                                        )}
                                      </div>
                                    )}
                                  </div>
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-4 align-top">
                              <div className="grid min-h-[108px] grid-rows-[56px_40px] gap-3">
                                <div className="flex items-start justify-center">
                                  {readOnly ? (
                                    <div className="inline-flex min-w-16 items-center justify-center rounded-full bg-blue-50 px-3 py-1.5 text-sm font-semibold text-blue-700">
                                      {quantity > 0 ? `${quantity} 台` : "—"}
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
                                        "w-full max-w-[120px] text-center font-medium"
                                      )}
                                      placeholder={frameNumbers.length > 0 ? String(frameNumbers.length) : "数量"}
                                    />
                                  )}
                                </div>
                                <div />
                              </div>
                            </td>
                            <td className="px-4 py-4 align-top">
                              <div className="grid min-h-[108px] grid-rows-[56px_40px] gap-3">
                                <div className="flex items-start justify-center">
                                  <div className="relative w-full max-w-[140px]">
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
                                        "w-full pl-8 pr-3 text-center font-medium"
                                      )}
                                    />
                                  </div>
                                </div>
                                <div />
                              </div>
                            </td>
                            <td className="px-4 py-4 text-center align-top">
                              <div className="grid min-h-[108px] grid-rows-[56px_40px] gap-3">
                                <div className="flex items-start justify-center">
                                  <div>
                                    <div className="text-lg font-semibold text-gray-900">¥{formatPrice(lineTotal)}</div>
                                    <div className="mt-1 text-xs text-gray-400">
                                      {quantity > 0 ? `${quantity}台 × ${formatPrice(unitCost)}元` : "待计算"}
                                    </div>
                                  </div>
                                </div>
                                <div />
                              </div>
                            </td>
                            {!readOnly && (
                              <td className="px-4 py-4 text-center align-top">
                                <div className="grid min-h-[108px] grid-rows-[56px_40px] gap-3">
                                  <div className="flex items-start justify-center">
                                    <button
                                      onClick={() => removeRow(row.tempId)}
                                      className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-red-500 hover:bg-red-50"
                                    >
                                      <Trash2 size={16} />
                                    </button>
                                  </div>
                                  <div />
                                </div>
                              </td>
                            )}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="rounded-2xl border border-gray-100 bg-white px-5 py-4">
                <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
                  <div className="flex flex-col gap-3">
                    <div className="flex min-h-10 items-center gap-2">
                      <div className="h-8 w-1 rounded-full bg-blue-600" />
                      <h4 className="text-base font-semibold text-gray-900">备注</h4>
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
                          "w-full min-h-[112px] resize-y rounded-xl border border-gray-200 bg-white px-3 py-3 pb-8 text-sm text-gray-900 outline-none transition-colors placeholder:text-gray-400 focus:border-blue-400 focus:ring-2 focus:ring-blue-500/20",
                          readOnly && "cursor-default bg-gray-50 text-gray-500 focus:border-gray-200 focus:ring-0"
                        )}
                      />
                      <div className="pointer-events-none absolute bottom-3 right-3 text-xs text-gray-400">
                        {normalizeRemarkText(form.remark).length}/500
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-col gap-3">
                    <div className="flex min-h-10 items-center justify-between gap-3">
                      <div className="flex items-center gap-2">
                        <div className="h-8 w-1 rounded-full bg-blue-600" />
                        <h4 className="text-base font-semibold text-gray-900">附件</h4>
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
                        "rounded-xl border border-dashed border-gray-200 bg-gray-50/60 p-3",
                        attachmentsDragActive && "border-blue-400 bg-blue-50",
                        form.attachments.length === 0 && !readOnly && "cursor-pointer transition-colors hover:border-blue-300 hover:bg-blue-50/60",
                        form.attachments.length === 0 && "flex min-h-[112px] items-center justify-center"
                      )}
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
                          <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-white text-blue-600 shadow-sm ring-1 ring-gray-200">
                            {attachmentsUploading ? (
                              <Loader2 size={18} className="animate-spin" />
                            ) : (
                              <Upload size={18} />
                            )}
                          </div>
                          <p className="text-sm font-medium text-gray-700">
                            {readOnly ? "暂无附件" : attachmentsUploading ? "上传中..." : "上传附件"}
                          </p>
                          <p className="mt-1 text-xs leading-5 text-gray-400">
                            {readOnly ? "当前入库单还没有上传附件" : "支持点击或拖放上传图片、文档、音频、视频等常见文件格式"}
                          </p>
                        </div>
                      ) : (
                        <div className="space-y-2">
                          {form.attachments.map((attachment) => {
                            const isImage = (attachment.content_type ?? "").startsWith("image/");
                            return (
                              <div
                                key={attachment.object_key}
                                className="flex items-center justify-between gap-3 rounded-xl border border-gray-200 bg-white px-3 py-2"
                              >
                                <div className="min-w-0 flex items-center gap-2">
                                  {isImage ? (
                                    <FileImage size={16} className="text-blue-600" />
                                  ) : (
                                    <FileText size={16} className="text-gray-500" />
                                  )}
                                  <div className="min-w-0">
                                    <a
                                      href={attachment.public_url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="block truncate text-sm font-medium text-gray-800 hover:text-blue-600 hover:underline"
                                    >
                                      {attachment.file_name}
                                    </a>
                                    <p className="text-xs text-gray-400">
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
          </div>

          <div className="border-t border-gray-100 bg-white px-6 py-4">
            {validationError && (
              <div className="mb-4 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">
                <AlertCircle size={16} className="mt-0.5 flex-shrink-0" />
                <span>{validationError}</span>
              </div>
            )}

            <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div className="rounded-2xl bg-gray-50 px-4 py-3 text-sm text-gray-600">
                <div className="flex flex-wrap items-center gap-5">
                  <span>车型数：<strong className="text-gray-900">{summary.vehicleTypes}</strong></span>
                  <span>总数量：<strong className="text-gray-900">{summary.quantity}</strong></span>
                  <span>合计金额：<strong className="text-gray-900">¥{formatPrice(summary.amount)}</strong></span>
                </div>
              </div>

              <div className="flex flex-wrap justify-end gap-3">
                <button
                  onClick={handleAttemptClose}
                  className="h-11 rounded-xl border border-gray-200 px-5 text-sm font-medium text-gray-700 hover:bg-gray-50"
                >
                  {readOnly ? "关闭" : "取消"}
                </button>
                {!readOnly && (
                  <button
                    onClick={() => void handleSaveDraft()}
                    disabled={busy}
                    className="inline-flex h-11 items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-5 text-sm font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-60"
                  >
                    {busy ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
                    保存草稿
                  </button>
                )}
                {!readOnly && (
                  <button
                    onClick={() => void handleConfirm()}
                    disabled={busy}
                    className="inline-flex h-11 items-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
                  >
                    {busy ? <Loader2 size={15} className="animate-spin" /> : null}
                    确认入库
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {closePromptOpen && !readOnly && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center px-4">
          <div className="absolute inset-0 bg-black/45" onClick={() => setClosePromptOpen(false)} />
          <div className="relative w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-50 text-blue-600">
              <Save size={22} />
            </div>
            <h4 className="text-center text-xl font-semibold text-gray-900">当前表单尚未保存</h4>
            <p className="mt-3 text-center text-sm leading-6 text-gray-500">
              你可以先保存为草稿，之后继续编辑；也可以直接返回表单，或放弃本次未保存修改。
            </p>
            <div className="mt-6 grid gap-3">
              <button
                onClick={() => void handleSaveDraft(true)}
                disabled={busy}
                className="h-11 rounded-xl bg-blue-600 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
              >
                保存草稿
              </button>
              <button
                onClick={() => setClosePromptOpen(false)}
                className="h-11 rounded-xl border border-gray-200 text-sm font-medium text-gray-700 hover:bg-gray-50"
              >
                继续编辑
              </button>
              <button
                onClick={onClose}
                className="h-11 rounded-xl border border-red-200 text-sm font-medium text-red-600 hover:bg-red-50"
              >
                不保存并关闭
              </button>
            </div>
          </div>
        </div>
      )}

      {frameEditorRow && !readOnly && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center px-4">
          <div className="absolute inset-0 bg-black/45" onClick={() => setFrameEditorRowId(null)} />
          <div className="relative w-full max-w-3xl rounded-2xl bg-white p-6 shadow-2xl">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h4 className="text-xl font-semibold text-gray-900">批量录入车架号</h4>
                <p className="mt-1 text-sm text-gray-500">
                  支持一行一个，也支持粘贴逗号分隔内容，系统会自动识别。
                </p>
              </div>
              <button
                type="button"
                onClick={() => setFrameEditorRowId(null)}
                className="flex h-9 w-9 items-center justify-center rounded-full text-gray-400 hover:bg-gray-100 hover:text-gray-600"
              >
                <X size={18} />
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
                    frameEditorExpectedLength
                      ? `每行一个车架号，或粘贴逗号分隔内容（每台 ${frameEditorExpectedLength} 位）`
                      : "每行一个车架号，或粘贴逗号分隔内容"
                  }
                  className="w-full resize-y rounded-xl border border-gray-200 bg-white px-3 py-3 font-mono text-sm text-gray-900 outline-none transition-colors placeholder:font-sans placeholder:text-gray-400 focus:border-blue-400 focus:ring-2 focus:ring-blue-500/20"
                />
                <p className="text-xs text-gray-400">
                  当前会自动同步数量输入框；若数量与车架号数不一致，保存时会提示。
                </p>
              </div>

              <div className="space-y-3">
                <div className="rounded-2xl border border-gray-100 bg-gray-50 p-4">
                  <div className="space-y-3 text-sm">
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500">已录入</span>
                      <span className="font-semibold text-gray-900">{frameEditorStats?.count ?? 0} 个</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500">重复车架号</span>
                      <span className={cn("font-semibold", (frameEditorStats?.duplicates.size ?? 0) > 0 ? "text-red-600" : "text-gray-900")}>
                        {frameEditorStats?.duplicates.size ?? 0} 个
                      </span>
                    </div>
                    {frameEditorExpectedLength && (
                      <div className="flex items-center justify-between">
                        <span className="text-gray-500">长度错误</span>
                        <span className={cn("font-semibold", (frameEditorStats?.invalidLengthCount ?? 0) > 0 ? "text-red-600" : "text-gray-900")}>
                          {frameEditorStats?.invalidLengthCount ?? 0} 个
                        </span>
                      </div>
                    )}
                  </div>
                </div>

                {(frameEditorStats?.duplicates.size ?? 0) > 0 && (
                  <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-3 text-xs text-red-600">
                    重复车架号：{Array.from(frameEditorStats?.duplicates ?? []).join("，")}
                  </div>
                )}
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button
                type="button"
                onClick={() => setFrameEditorRowId(null)}
                className="h-11 rounded-xl bg-blue-600 px-5 text-sm font-medium text-white hover:bg-blue-700"
              >
                完成
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </label>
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
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-medium text-gray-500">{label}</span>
      {children}
    </label>
  );
}

function inputClassName(disabled: boolean) {
  return cn(
    "h-11 w-full rounded-xl border border-gray-200 bg-white px-3 text-sm text-gray-900 outline-none transition-colors placeholder:text-gray-400 focus:border-blue-400 focus:ring-2 focus:ring-blue-500/20",
    disabled && "cursor-default bg-gray-50 text-gray-500 focus:border-gray-200 focus:ring-0"
  );
}

function compactInputClassName(disabled: boolean) {
  return cn(
    "h-9 w-full rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-900 outline-none transition-colors placeholder:text-gray-400 focus:border-blue-400 focus:ring-2 focus:ring-blue-500/20",
    disabled && "cursor-default bg-gray-50 text-gray-500 focus:border-gray-200 focus:ring-0"
  );
}
