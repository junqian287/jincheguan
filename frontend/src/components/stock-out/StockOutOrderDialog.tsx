"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Loader2, Plus, Save, Search, Trash2, X } from "lucide-react";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import { formatPrice } from "@/lib/utils";
import type {
  StockOutMeta,
  StockOutOrderDetail,
  StockOutOrderItemInput,
  StockOutType,
} from "@/types/stock-out";

type DialogMode = "create" | "edit" | "view";

interface DraftRow {
  tempId: string;
  vehicle_id: string;
  selected_color: string;
  sku_id: string;
  unit_price: string;
  remark: string;
  frame_numbers: string[];
}

interface FormState {
  outbound_type: StockOutType;
  outbound_date: string;
  customer_name: string;
  handler_name: string;
  warehouse_name: string;
  remark: string;
  items: DraftRow[];
}

interface StockOutOrderDialogProps {
  open: boolean;
  mode: DialogMode;
  order: StockOutOrderDetail | null;
  meta: StockOutMeta | undefined;
  busy: boolean;
  onClose: () => void;
  onSaveDraft: (payload: DialogPayload) => Promise<StockOutOrderDetail>;
  onConfirm: (payload: DialogPayload) => Promise<StockOutOrderDetail>;
}

export interface DialogPayload {
  outbound_type: StockOutType;
  outbound_at?: string;
  customer_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: StockOutOrderItemInput[];
}

const DEFAULT_HANDLER = "陈学文";

function makeRow(overrides?: Partial<DraftRow>): DraftRow {
  return {
    tempId: Math.random().toString(36).slice(2, 10),
    vehicle_id: "",
    selected_color: "",
    sku_id: "",
    unit_price: "",
    remark: "",
    frame_numbers: [],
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

function toOutboundIso(value: string) {
  const now = new Date();
  const date = new Date(`${value}T00:00:00`);
  date.setHours(now.getHours(), now.getMinutes(), now.getSeconds(), now.getMilliseconds());
  return date.toISOString();
}

function mapOrderToForm(order: StockOutOrderDetail | null, meta: StockOutMeta | undefined): FormState {
  if (!order) {
    return {
      outbound_type: "批发",
      outbound_date: todayString(),
      customer_name: "",
      handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
      warehouse_name: meta?.warehouses[0] ?? "主仓库",
      remark: "",
      items: [makeRow()],
    };
  }

  return {
    outbound_type: order.outbound_type,
    outbound_date: toInputDate(order.outbound_at),
    customer_name: order.customer_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: order.warehouse_name || meta?.warehouses[0] || "主仓库",
    remark: order.remark ?? "",
    items: order.items.length
      ? order.items.map((item) =>
          makeRow({
            sku_id: item.sku_id,
            vehicle_id: item.vehicle_id,
            selected_color: item.sku_color ?? "",
            unit_price: item.unit_price,
            remark: item.remark ?? "",
            frame_numbers: item.frame_numbers ?? [],
          })
        )
      : [makeRow()],
  };
}

function parseMoney(value: string) {
  if (!value.trim()) return undefined;
  const num = Number(value);
  return Number.isFinite(num) ? num : undefined;
}

function getFingerprint(form: FormState) {
  return JSON.stringify(form);
}

export function StockOutOrderDialog({
  open,
  mode,
  order,
  meta,
  busy,
  onClose,
  onSaveDraft,
  onConfirm,
}: StockOutOrderDialogProps) {
  const readOnly = mode === "view";
  const [form, setForm] = useState<FormState>(() => mapOrderToForm(order, meta));
  const [initialFingerprint, setInitialFingerprint] = useState(() => getFingerprint(mapOrderToForm(order, meta)));
  const [validationError, setValidationError] = useState<string | null>(null);
  const [vehiclePickerRowId, setVehiclePickerRowId] = useState<string | null>(null);
  const [framePickerRowId, setFramePickerRowId] = useState<string | null>(null);
  const [vehicleSearch, setVehicleSearch] = useState("");
  const [frameSearch, setFrameSearch] = useState("");

  useEffect(() => {
    if (!open) return;
    const next = mapOrderToForm(order, meta);
    setForm(next);
    setInitialFingerprint(getFingerprint(next));
    setValidationError(null);
    setVehiclePickerRowId(null);
    setFramePickerRowId(null);
    setVehicleSearch("");
    setFrameSearch("");
  }, [open, order, meta]);

  const products = meta?.product_options ?? [];
  const vehicleOptions = useMemo(() => {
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
        default_unit_price: string | null;
        available: boolean;
        unavailable_reason: string | null | undefined;
        skus: typeof products;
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
        default_unit_price: item.default_unit_price,
        available: item.available !== false,
        unavailable_reason: item.unavailable_reason,
        skus: [item],
      });
    }

    return Array.from(map.values());
  }, [products]);
  const productOptions = useMemo(
    () =>
      products.map((item) => ({
        ...item,
        description: `${item.brand} · 库存 ${item.current_stock} / 可出库车架号 ${item.tracked_stock}`,
      })),
    [products]
  );
  const outboundTypeOptions = (meta?.outbound_types ?? ["批发", "零售", "其他"]).map((item) => ({
    value: item,
    label: item,
  }));
  const activeVehicleRow = form.items.find((item) => item.tempId === vehiclePickerRowId) ?? null;
  const activeFrameRow = form.items.find((item) => item.tempId === framePickerRowId) ?? null;
  const filteredVehicleOptions = vehicleOptions.filter((item) => {
    const keyword = vehicleSearch.trim().toLowerCase();
    if (!keyword) return true;
    return [
      item.label,
      item.brand,
      item.model_name,
      item.vehicle_category,
      item.vehicle_type ?? "",
    ]
      .join(" ")
      .toLowerCase()
      .includes(keyword);
  });
  const activeFrameProduct = productOptions.find((item) => item.sku_id === activeFrameRow?.sku_id) ?? null;
  const filteredFrameNumbers = (activeFrameProduct?.available_frame_numbers ?? []).filter((item) =>
    item.toLowerCase().includes(frameSearch.trim().toLowerCase())
  );

  if (!open) return null;

  const dirty = getFingerprint(form) !== initialFingerprint;
  const totalAmount = form.items.reduce((sum, row) => {
    const unitPrice = Number(row.unit_price);
    if (!Number.isFinite(unitPrice)) return sum;
    return sum + row.frame_numbers.length * unitPrice;
  }, 0);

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
    if (!vehicle) return;

    const colorOptions = vehicle.skus.filter((item) => item.available !== false && item.color);
    const noColorSku = vehicle.skus.find((item) => item.available !== false && !item.color);

    updateRow(tempId, (row) => ({
      ...row,
      vehicle_id: vehicleId,
      selected_color: colorOptions.length > 0 ? "" : noColorSku?.color ?? "",
      sku_id: colorOptions.length > 0 ? "" : noColorSku?.sku_id ?? "",
      frame_numbers: [],
      unit_price:
        row.unit_price || !vehicle.default_unit_price ? row.unit_price : vehicle.default_unit_price,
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
        frame_numbers: [],
        unit_price:
          row.unit_price || !matchedSku?.default_unit_price ? row.unit_price : matchedSku.default_unit_price,
      };
    });
  }

  function toggleFrameNumber(tempId: string, frameNumber: string, checked: boolean) {
    updateRow(tempId, (current) => ({
      ...current,
      frame_numbers: checked
        ? [...current.frame_numbers, frameNumber]
        : current.frame_numbers.filter((item) => item !== frameNumber),
    }));
  }

  async function handleSubmit(kind: "draft" | "confirm") {
    const items: StockOutOrderItemInput[] = [];
    for (const row of form.items) {
      if (!row.sku_id) continue;
      const quantity = row.frame_numbers.length;
      if (!Number.isInteger(quantity) || quantity <= 0) {
        setValidationError("每条明细都必须至少选择一个车架号");
        return;
      }
      items.push({
        sku_id: row.sku_id,
        quantity,
        unit_price: parseMoney(row.unit_price),
        frame_numbers: row.frame_numbers,
        remark: row.remark.trim() || undefined,
      });
    }

    if (items.length === 0) {
      setValidationError("至少需要一条出库明细");
      return;
    }

    if (kind === "confirm" && !form.customer_name.trim()) {
      setValidationError("确认出库前必须填写客户");
      return;
    }

    const payload: DialogPayload = {
      outbound_type: form.outbound_type,
      outbound_at: toOutboundIso(form.outbound_date),
      customer_name: form.customer_name.trim() || undefined,
      handler_name: form.handler_name.trim() || undefined,
      warehouse_name: form.warehouse_name.trim() || undefined,
      remark: form.remark.trim() || undefined,
      items,
    };

    try {
      setValidationError(null);
      if (kind === "draft") {
        await onSaveDraft(payload);
        return;
      }
      await onConfirm(payload);
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "提交失败");
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4 py-6">
      <div className="flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
          <div>
            <h3 className="text-xl font-semibold text-gray-900">
              {mode === "create" ? "新建出库单" : mode === "edit" ? "编辑出库单" : "查看出库单"}
            </h3>
          </div>
          <button
            onClick={onClose}
            className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
          >
            <X size={18} />
          </button>
        </div>

        <div className="overflow-auto px-6 py-5">
          <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-5">
            <Field label="出库类型">
              <PortalDropdown
                value={form.outbound_type}
                onChange={(value) => updateForm("outbound_type", value as StockOutType)}
                options={outboundTypeOptions}
                placeholder="选择出库类型"
                disabled={readOnly}
              />
            </Field>
            <Field label="出库日期">
              <input
                type="date"
                value={form.outbound_date}
                onChange={(e) => updateForm("outbound_date", e.target.value)}
                disabled={readOnly}
                className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
              />
            </Field>
            <Field label="客户">
              <PortalDropdown
                value={form.customer_name}
                onChange={(value) => updateForm("customer_name", value)}
                options={(meta?.customers ?? []).map((item) => ({
                  value: item,
                  label: item,
                }))}
                disabled={readOnly}
                className="h-11 w-full rounded-xl"
                placeholder="选择客户 / 经销商"
              />
            </Field>
            <Field label="经办人">
              <input
                list="stock-out-handlers"
                value={form.handler_name}
                onChange={(e) => updateForm("handler_name", e.target.value)}
                disabled={readOnly}
                className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
              />
              <datalist id="stock-out-handlers">
                {(meta?.handlers ?? []).map((item) => (
                  <option key={item} value={item} />
                ))}
              </datalist>
            </Field>
            <Field label="仓库">
              <input
                value={form.warehouse_name}
                onChange={(e) => updateForm("warehouse_name", e.target.value)}
                disabled={readOnly}
                className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
              />
            </Field>
          </div>

          <div className="mt-6 rounded-2xl border border-gray-100">
            <div className="flex items-center justify-between border-b border-gray-100 px-5 py-4">
              <div>
                <h4 className="text-sm font-semibold text-gray-900">出库明细</h4>
              </div>
              {!readOnly ? (
                <button
                  onClick={() => setForm((prev) => ({ ...prev, items: [...prev.items, makeRow()] }))}
                  className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-3 py-2 text-sm text-gray-700 transition hover:bg-gray-50"
                >
                  <Plus size={16} />
                  添加明细
                </button>
              ) : null}
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[1180px] text-sm">
                <thead className="bg-gray-50 text-xs text-gray-500">
                  <tr>
                    <th className="px-4 py-3 text-left font-medium">车型</th>
                    <th className="px-4 py-3 text-left font-medium">颜色</th>
                    <th className="px-4 py-3 text-left font-medium">库存信息</th>
                    <th className="px-4 py-3 text-left font-medium">车架号选择</th>
                    <th className="px-4 py-3 text-left font-medium">出库数量</th>
                    <th className="px-4 py-3 text-left font-medium">单价</th>
                    <th className="px-4 py-3 text-left font-medium">备注</th>
                    <th className="px-4 py-3 text-right font-medium">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {form.items.map((row) => {
                    const product = productOptions.find((item) => item.sku_id === row.sku_id);
                    const vehicle = vehicleOptions.find((item) => item.vehicle_id === row.vehicle_id);
                    const colorOptions =
                      vehicle?.skus.filter((item) => item.available !== false && item.color) ?? [];
                    const rowColor = row.selected_color || "无颜色区分";
                    return (
                      <tr key={row.tempId} className="border-t border-gray-100 align-top">
                        <td className="px-4 py-4">
                          <button
                            type="button"
                            onClick={() => {
                              setVehiclePickerRowId(row.tempId);
                              setVehicleSearch("");
                            }}
                            disabled={readOnly}
                            className="flex h-11 w-full items-center justify-between rounded-xl border border-gray-200 px-3 text-sm text-left transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:bg-gray-50"
                          >
                            <span className={row.vehicle_id ? "text-gray-900" : "text-gray-400"}>
                              {vehicle?.label ?? "请选择车型"}
                            </span>
                          </button>
                          {vehicle ? (
                            <div className="mt-2 text-xs text-gray-500">
                              {vehicle.brand} · {vehicle.vehicle_category}
                              {vehicle.vehicle_type ? ` · ${vehicle.vehicle_type}` : ""}
                            </div>
                          ) : null}
                        </td>
                        <td className="px-4 py-4">
                          {readOnly ? (
                            <div className="inline-flex h-11 min-w-28 items-center rounded-xl border border-gray-200 bg-gray-50 px-3 text-sm text-gray-700">
                              {rowColor}
                            </div>
                          ) : colorOptions.length > 0 ? (
                            <PortalDropdown
                              value={row.selected_color}
                              onChange={(value) => handleSelectColor(row.tempId, value)}
                              options={colorOptions.map((item) => ({
                                value: item.color ?? "",
                                label: item.color ?? "",
                              }))}
                              placeholder="请选择颜色"
                              disabled={readOnly || !row.vehicle_id}
                            />
                          ) : (
                            <div className="inline-flex h-11 min-w-28 items-center rounded-xl border border-gray-200 px-3 text-sm text-gray-500">
                              {vehicle ? "无颜色区分" : "请先选车型"}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-4 text-xs text-gray-600">
                          {product ? (
                            <div className="space-y-1">
                              <div>总库存：{product.current_stock} 台</div>
                              <div>可出库车架号：{product.tracked_stock} 台</div>
                            </div>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="px-4 py-4">
                          {readOnly ? (
                            <div className="flex min-h-11 w-full flex-wrap gap-1.5 rounded-xl border border-gray-200 bg-gray-50 px-3 py-3 text-left">
                              {row.frame_numbers.length > 0 ? (
                                row.frame_numbers.map((frameNumber) => (
                                  <span
                                    key={frameNumber}
                                    className="rounded-full bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700"
                                  >
                                    {frameNumber}
                                  </span>
                                ))
                              ) : (
                                <span className="text-sm text-gray-400">无车架号</span>
                              )}
                            </div>
                          ) : product && product.available_frame_numbers.length > 0 ? (
                            <button
                              type="button"
                              onClick={() => {
                                setFramePickerRowId(row.tempId);
                                setFrameSearch("");
                              }}
                              disabled={readOnly}
                              className="flex min-h-11 w-full items-start justify-between rounded-xl border border-gray-200 px-3 py-3 text-left transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:bg-gray-50"
                            >
                              <div className="min-w-0">
                                {row.frame_numbers.length > 0 ? (
                                  <div className="flex flex-wrap gap-1.5">
                                    {row.frame_numbers.slice(0, 3).map((frameNumber) => (
                                      <span
                                        key={frameNumber}
                                        className="rounded-full bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700"
                                      >
                                        {frameNumber}
                                      </span>
                                    ))}
                                    {row.frame_numbers.length > 3 ? (
                                      <span className="rounded-full bg-gray-100 px-2 py-1 text-xs text-gray-600">
                                        +{row.frame_numbers.length - 3}
                                      </span>
                                    ) : null}
                                  </div>
                                ) : (
                                  <span className="text-sm text-gray-400">请选择车架号</span>
                                )}
                              </div>
                            </button>
                          ) : (
                            <div className="rounded-xl border border-dashed border-gray-200 px-3 py-4 text-xs text-gray-400">
                              {product ? "暂无可选车架号" : "请先选择商品"}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-4">
                          <div className="inline-flex h-11 min-w-20 items-center rounded-xl border border-gray-200 px-3 text-sm text-gray-700">
                            {row.frame_numbers.length}
                          </div>
                        </td>
                        <td className="px-4 py-4">
                          <input
                            type="number"
                            min={0}
                            step="0.01"
                            value={row.unit_price}
                            onChange={(e) =>
                              updateRow(row.tempId, (current) => ({ ...current, unit_price: e.target.value }))
                            }
                            disabled={readOnly}
                            className="h-11 w-32 rounded-xl border border-gray-200 px-3 text-sm"
                          />
                        </td>
                        <td className="px-4 py-4">
                          <input
                            value={row.remark}
                            onChange={(e) =>
                              updateRow(row.tempId, (current) => ({ ...current, remark: e.target.value }))
                            }
                            disabled={readOnly}
                            className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                          />
                        </td>
                        <td className="px-4 py-4 text-right">
                          {!readOnly ? (
                            <button
                              onClick={() =>
                                setForm((prev) => ({
                                  ...prev,
                                  items: prev.items.length === 1
                                    ? [makeRow()]
                                    : prev.items.filter((item) => item.tempId !== row.tempId),
                                }))
                              }
                              className="inline-flex rounded-lg p-2 text-gray-400 transition hover:bg-red-50 hover:text-red-600"
                            >
                              <Trash2 size={16} />
                            </button>
                          ) : null}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="mt-4 flex items-center justify-between rounded-2xl bg-gray-50 px-5 py-4">
            <div className="ml-auto text-right">
              <div className="text-xs text-gray-500">预计出库金额</div>
              <div className="mt-1 text-2xl font-semibold text-gray-900">{formatPrice(totalAmount)}</div>
            </div>
          </div>

          {validationError ? (
            <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {validationError}
            </div>
          ) : null}
        </div>

        <div className="flex items-center justify-between border-t border-gray-100 px-6 py-4">
          <div className="text-sm text-gray-500">
            {order ? `单号：${order.order_no}` : "新建后将自动生成出库单号"}
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={onClose}
              className="rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-700 transition hover:bg-gray-50"
            >
              关闭
            </button>
            {!readOnly ? (
              <button
                onClick={() => void handleSubmit("draft")}
                disabled={busy || !dirty}
                className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-700 transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busy ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
                保存草稿
              </button>
            ) : null}
            {!readOnly ? (
              <button
                onClick={() => void handleSubmit("confirm")}
                disabled={busy}
                className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {busy ? <Loader2 size={16} className="animate-spin" /> : null}
                确认出库
              </button>
            ) : null}
          </div>
        </div>
      </div>

      {vehiclePickerRowId ? (
        <PickerModal title="选择车型" onClose={() => setVehiclePickerRowId(null)}>
          <SearchInput
            value={vehicleSearch}
            onChange={setVehicleSearch}
            placeholder="搜索车型、品牌、分类"
          />
          <div className="mt-4 max-h-[52vh] overflow-auto rounded-2xl border border-gray-100">
            {filteredVehicleOptions.length > 0 ? (
              filteredVehicleOptions.map((item) => (
                <button
                  key={item.vehicle_id}
                  type="button"
                  disabled={item.available === false}
                  onClick={() => {
                    if (!activeVehicleRow) return;
                    handleSelectVehicle(activeVehicleRow.tempId, item.vehicle_id);
                    setVehiclePickerRowId(null);
                  }}
                  className="flex w-full items-start justify-between border-b border-gray-100 px-4 py-3 text-left transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:bg-gray-50"
                >
                  <div>
                    <div className="text-sm font-medium text-gray-900">{item.label}</div>
                    <div className="mt-1 text-xs text-gray-500">
                      {item.brand} · {item.vehicle_category}
                      {item.vehicle_type ? ` · ${item.vehicle_type}` : ""}
                    </div>
                  </div>
                  {item.available === false ? (
                    <span className="ml-3 text-xs text-red-500">{item.unavailable_reason}</span>
                  ) : null}
                </button>
              ))
            ) : (
              <EmptyState text="没有匹配的车型" />
            )}
          </div>
        </PickerModal>
      ) : null}

      {framePickerRowId ? (
        <PickerModal title="选择车架号" onClose={() => setFramePickerRowId(null)}>
          <SearchInput
            value={frameSearch}
            onChange={setFrameSearch}
            placeholder="搜索车架号"
          />
          {activeFrameProduct ? (
            <div className="mt-3 text-xs text-gray-500">
              当前款式：{activeFrameProduct.label}，可选 {activeFrameProduct.available_frame_numbers.length} 台
            </div>
          ) : null}
          <div className="mt-4 max-h-[52vh] overflow-auto rounded-2xl border border-gray-100">
            {activeFrameRow && filteredFrameNumbers.length > 0 ? (
              filteredFrameNumbers.map((frameNumber) => {
                const checked = activeFrameRow.frame_numbers.includes(frameNumber);
                return (
                  <label
                    key={frameNumber}
                    className="flex cursor-pointer items-center gap-3 border-b border-gray-100 px-4 py-3 hover:bg-gray-50"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(e) => toggleFrameNumber(activeFrameRow.tempId, frameNumber, e.target.checked)}
                      className="h-4 w-4 rounded border-gray-300"
                    />
                    <span className="text-sm font-medium text-gray-900">{frameNumber}</span>
                  </label>
                );
              })
            ) : (
              <EmptyState text={activeFrameProduct ? "没有匹配的车架号" : "请先选择颜色款式"} />
            )}
          </div>
          <div className="mt-4 flex justify-end">
            <button
              type="button"
              onClick={() => setFramePickerRowId(null)}
              className="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700"
            >
              完成选择
            </button>
          </div>
        </PickerModal>
      ) : null}
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </label>
  );
}

function PickerModal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/40 px-4">
      <div className="w-full max-w-2xl rounded-3xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
          <h4 className="text-lg font-semibold text-gray-900">{title}</h4>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
          >
            <X size={18} />
          </button>
        </div>
        <div className="px-6 py-5">{children}</div>
      </div>
    </div>
  );
}

function SearchInput({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <div className="relative">
      <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-11 w-full rounded-xl border border-gray-200 pl-10 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400"
      />
    </div>
  );
}

function EmptyState({ text }: { text: string }) {
  return <div className="px-4 py-12 text-center text-sm text-gray-400">{text}</div>;
}
