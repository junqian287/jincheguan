"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Loader2, Plus, Save, Trash2, X } from "lucide-react";
import {
  PortalDropdown,
  type PortalDropdownOption as DropdownOption,
} from "@/components/ui/PortalDropdown";
import { cn, formatPrice } from "@/lib/utils";
import type {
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
  items: StockInOrderItemInput[];
}

const DEFAULT_HANDLER = "陈学文";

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
    .replace(/\s+/g, ",")
    .replace(/[^A-Z0-9,，]/g, "")
    .replace(/，+/g, ",")
    .replace(/,+/g, ",")
    .replace(/^,|,$/g, "");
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
      items: [makeRow()],
    };
  }

  return {
    inbound_date: toInputDate(order.inbound_at),
    supplier_name: order.supplier_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: order.warehouse_name || meta?.warehouses[0] || "主仓库",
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

function getFingerprint(form: FormState) {
  return JSON.stringify({
    inbound_date: form.inbound_date,
    supplier_name: form.supplier_name.trim(),
    handler_name: form.handler_name.trim(),
    warehouse_name: form.warehouse_name.trim(),
    remark: form.remark.trim(),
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

  useEffect(() => {
    if (!open) return;
    const next = mapOrderToForm(order, meta);
    setForm(next);
    setInitialFingerprint(getFingerprint(next));
    setValidationError(null);
    setClosePromptOpen(false);
  }, [open, order, meta]);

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
      remark: form.remark.trim() || undefined,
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
                <div className="mt-2">
                  <InlineField label="备注">
                    <input
                      type="text"
                      value={form.remark}
                      disabled={readOnly}
                      onChange={(e) => updateForm("remark", e.target.value)}
                      placeholder="补充说明，可选"
                      className={compactInputClassName(readOnly)}
                    />
                  </InlineField>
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
                        <th className="w-[27%] px-5 py-3 text-left font-medium">商品信息</th>
                        <th className="w-[10%] px-4 py-3 text-center font-medium">颜色</th>
                        <th className="w-[18%] px-4 py-3 text-left font-medium">车架号</th>
                        <th className="w-[10%] px-4 py-3 text-center font-medium">当前库存（台）</th>
                        <th className="w-[10%] px-4 py-3 text-center font-medium">数量</th>
                        <th className="w-[11%] px-4 py-3 text-center font-medium">进价（元）</th>
                        <th className="w-[12%] px-4 py-3 text-center font-medium">小计（元）</th>
                        {!readOnly && <th className="w-[6%] px-4 py-3 text-center font-medium">操作</th>}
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
                        const currentStock = product ? product.current_stock : "—";
                        const colorSelectOptions: DropdownOption[] = colorOptions.map((item) => ({
                          value: item.color ?? "",
                          label: item.color ?? "",
                        }));
                        return (
                          <tr key={row.tempId} className="border-t border-gray-100 hover:bg-gray-50/40">
                            <td className="px-5 py-4">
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
                                <div className="space-y-3">
                                  <div className="flex min-h-11 items-center justify-start">
                                    <PortalDropdown
                                      value={row.vehicle_id}
                                      onChange={(value) => handleSelectVehicle(row.tempId, value)}
                                      options={vehicleSelectOptions}
                                      placeholder="选择车型"
                                      className="w-full max-w-[320px]"
                                    />
                                  </div>
                                  <div className="flex min-h-6 flex-wrap gap-2 pt-1 text-xs text-gray-500">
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
                                <div className="flex min-h-11 items-center justify-center">
                                  <PortalDropdown
                                    value={colorValue}
                                    onChange={(value) => handleSelectColor(row.tempId, value)}
                                    options={colorSelectOptions}
                                    placeholder={colorOptions.length > 0 ? "选择颜色" : "无颜色"}
                                    className="w-full max-w-[140px]"
                                    disabled={!vehicle || colorOptions.length === 0}
                                  />
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-4 align-top">
                              {readOnly ? (
                                <div className="flex min-h-11 items-center text-sm text-gray-700">
                                  {sourceItem?.frame_numbers?.length ? sourceItem.frame_numbers.join("，") : "未录入"}
                                </div>
                              ) : (
                                <div className="flex min-h-11 items-center">
                                  <input
                                    type="text"
                                    value={row.frame_numbers_text}
                                    onChange={(e) =>
                                      updateRow(row.tempId, (current) => ({
                                        ...current,
                                        frame_numbers_text: normalizeFrameNumbersInput(e.target.value),
                                      }))
                                    }
                                    className={inputClassName(readOnly)}
                                    placeholder={
                                      vehicle?.vehicle_category === "三轮车"
                                        ? "多个 17 位车架号用逗号分隔"
                                        : vehicle?.vehicle_category === "两轮车"
                                          ? "多个 15 位车架号用逗号分隔"
                                          : "多个车架号用逗号分隔"
                                    }
                                  />
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-4 text-center align-top">
                              <div className="flex min-h-11 items-center justify-center">
                                <div className="inline-flex min-w-16 items-center justify-center rounded-full bg-slate-100 px-3 py-1.5 text-sm font-medium text-slate-700">
                                  {currentStock}{currentStock !== "—" ? " 台" : ""}
                                </div>
                              </div>
                            </td>
                            <td className="px-4 py-4 align-top">
                              <div className="flex min-h-11 items-center justify-center">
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
                                    placeholder={parseFrameNumbers(row.frame_numbers_text).length > 0 ? String(parseFrameNumbers(row.frame_numbers_text).length) : "数量"}
                                  />
                                )}
                              </div>
                            </td>
                            <td className="px-4 py-4 align-top">
                              <div className="flex min-h-11 items-center justify-center">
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
                            </td>
                            <td className="px-4 py-4 text-center align-top">
                              <div className="flex min-h-11 items-center justify-center">
                                <div>
                                  <div className="text-lg font-semibold text-gray-900">¥{formatPrice(lineTotal)}</div>
                                  <div className="mt-1 text-xs text-gray-400">
                                    {quantity > 0 ? `${quantity}台 × ${formatPrice(unitCost)}元` : "待计算"}
                                  </div>
                                </div>
                              </div>
                            </td>
                            {!readOnly && (
                              <td className="px-4 py-4 text-center align-top">
                                <div className="flex min-h-11 items-center justify-center">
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
                        );
                      })}
                    </tbody>
                  </table>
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
