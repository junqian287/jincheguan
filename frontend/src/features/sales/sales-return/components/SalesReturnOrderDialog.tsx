"use client";

import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, FileDown, Loader2, Printer, Save, X } from "lucide-react";
import { useAuth } from "@/shared/auth";
import { PortalDropdown } from "@/shared/ui";
import { fetchCounterparties } from "@/features/partners/api/counterparties";
import { matchesCounterpartyForBusiness, type SalesBusinessType } from "@/features/sales/lib/business";
import { useSalesReturnReturnableOrders } from "@/features/sales/sales-return/hooks/useSalesReturnOrders";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { cn, formatPrice } from "@/shared/lib/utils";
import type {
  SalesReturnMeta,
  SalesReturnOrderDetail,
  SalesReturnOrderItemInput,
  SalesReturnSourceOrderOption,
} from "@/features/sales/sales-return/types/sales-return";

interface DraftRow {
  tempId: string;
  from_label: string;
  vehicle_id: string;
  selected_color: string;
  sku_id: string;
  available_frame_numbers: string[];
  selected_frame_numbers: string[];
  unit_price: string;
}

interface FormState {
  return_date: string;
  customer_name: string;
  handler_name: string;
  warehouse_name: string;
  remark: string;
  items: DraftRow[];
}

export interface SalesReturnDialogPayload {
  business_type?: SalesBusinessType;
  return_at?: string;
  source_stock_out_order_id?: string;
  source_stock_out_order_no?: string;
  customer_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: SalesReturnOrderItemInput[];
}

interface SalesReturnOrderDialogProps {
  open: boolean;
  mode: "create" | "edit" | "view";
  order: SalesReturnOrderDetail | null;
  meta: SalesReturnMeta | undefined;
  businessType: SalesBusinessType;
  moduleLabel: string;
  customerLabel: string;
  busy: boolean;
  onClose: () => void;
  onSaveDraft: (payload: SalesReturnDialogPayload) => Promise<void>;
  onConfirm: (payload: SalesReturnDialogPayload) => Promise<void>;
  onPrint?: () => void;
  onExport?: () => void;
}

const DEFAULT_HANDLER = "";

function makeRow(overrides?: Partial<DraftRow>): DraftRow {
  return {
    tempId: Math.random().toString(36).slice(2, 10),
    from_label: "",
    vehicle_id: "",
    selected_color: "",
    sku_id: "",
    available_frame_numbers: [],
    selected_frame_numbers: [],
    unit_price: "",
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

function rowHasContent(row: DraftRow) {
  return Boolean(row.sku_id || row.selected_frame_numbers.length > 0);
}

function mapDefaultForm(meta: SalesReturnMeta | undefined): FormState {
  return {
    return_date: todayString(),
    customer_name: "",
    handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(undefined, meta?.warehouses),
    remark: "",
    items: [makeRow()],
  };
}

function mapOrderToForm(order: SalesReturnOrderDetail | null, meta: SalesReturnMeta | undefined): FormState {
  if (!order) return mapDefaultForm(meta);
  return {
    return_date: order.return_at.slice(0, 10),
    customer_name: order.customer_name ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(order.warehouse_name, meta?.warehouses),
    remark: order.remark ?? "",
    items:
      order.items.length > 0
        ? order.items.map((item) =>
            makeRow({
              from_label: item.sku_color ? `${item.vehicle_name} · ${item.sku_color}` : item.vehicle_name,
              vehicle_id: item.vehicle_id,
              selected_color: item.sku_color ?? "",
              sku_id: item.sku_id,
              available_frame_numbers: item.frame_numbers,
              selected_frame_numbers: item.frame_numbers,
              unit_price: item.unit_price,
            })
          )
        : [makeRow()],
  };
}

export function SalesReturnOrderDialog({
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
}: SalesReturnOrderDialogProps) {
  const { user } = useAuth();
  const currentHandlerName = user?.real_name?.trim() || meta?.handlers[0] || DEFAULT_HANDLER;
  const [form, setForm] = useState<FormState>(() => mapOrderToForm(order, meta));
  const [validationError, setValidationError] = useState<string | null>(null);
  const [customerQuery, setCustomerQuery] = useState("");
  const [customerDropdownOpen, setCustomerDropdownOpen] = useState(false);
  const [selectedStockOutOrderId, setSelectedStockOutOrderId] = useState<string | null>(null);
  const readonly = mode === "view";
  const customerBoxRef = useRef<HTMLDivElement>(null);
  const deferredCustomerQuery = useDeferredValue(customerQuery);

  useEffect(() => {
    if (!open) return;
    setForm(mapOrderToForm(order, meta));
    setValidationError(null);
    setCustomerQuery(order?.customer_name ?? "");
    setCustomerDropdownOpen(false);
    setSelectedStockOutOrderId(order?.source_stock_out_order_id ?? null);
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

  const returnableOrdersQuery = useSalesReturnReturnableOrders(
    !readonly && form.customer_name.trim() ? form.customer_name.trim() : undefined,
    businessType
  );
  const customerOrdersQuery = {
    isLoading: returnableOrdersQuery.isLoading,
    data: returnableOrdersQuery.data ?? [],
  };
  const customerSearchQuery = useQuery({
    queryKey: ["salesReturnCounterpartySearch", businessType, deferredCustomerQuery],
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
    () => customerOrdersQuery.data ?? [],
    [customerOrdersQuery.data]
  );

  const selectedCustomerOrder = useMemo(
    () => customerOrders.find((item) => item.id === selectedStockOutOrderId) ?? null,
    [customerOrders, selectedStockOutOrderId]
  );

  function buildRowsFromSourceOrder(orderSummary: SalesReturnSourceOrderOption) {
    const nextRows = orderSummary.items
      .map((item) => {
        if (item.frame_numbers.length === 0) return null;
        return makeRow({
          from_label: item.label,
          vehicle_id: item.vehicle_id,
          selected_color: item.sku_color ?? "",
          sku_id: item.sku_id,
          available_frame_numbers: item.frame_numbers,
          selected_frame_numbers: item.frame_numbers,
          unit_price: item.unit_price,
        });
      })
      .filter((row): row is DraftRow => Boolean(row));
    return nextRows.length > 0 ? nextRows : [makeRow()];
  }

  useEffect(() => {
    if (readonly || !selectedCustomerOrder) return;
    setForm((prev) => ({
      ...prev,
      items: buildRowsFromSourceOrder(selectedCustomerOrder),
    }));
    setValidationError(null);
  }, [readonly, selectedCustomerOrder]);

  useEffect(() => {
    if (readonly || !selectedStockOutOrderId) return;
    if (customerOrders.some((item) => item.id === selectedStockOutOrderId)) return;
    setSelectedStockOutOrderId(null);
    setForm((prev) => ({ ...prev, items: [makeRow()] }));
  }, [customerOrders, readonly, selectedStockOutOrderId]);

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

  function handleSelectStockOutOrder(orderSummary: SalesReturnSourceOrderOption) {
    setSelectedStockOutOrderId(orderSummary.id);
    setValidationError(null);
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

  function buildPayload(): SalesReturnDialogPayload {
    const errors: string[] = [];
    const cleanedRows = form.items.filter(rowHasContent);
    if (!form.return_date) errors.push("请选择退货日期");
    if (!form.customer_name.trim()) errors.push(`请填写${customerLabel}`);
    if (!readonly && !order && !selectedStockOutOrderId) errors.push("请先选择销售出库单");
    if (!form.handler_name.trim()) errors.push("请填写经办人");
    if (cleanedRows.length === 0) errors.push("请至少添加一条商品明细");

    const items: SalesReturnOrderItemInput[] = cleanedRows.map((row, index) => {
      if (!row.sku_id) errors.push(`第 ${index + 1} 行商品信息缺失`);
      const quantity = row.selected_frame_numbers.length;
      if (!Number.isInteger(quantity) || quantity <= 0) errors.push(`第 ${index + 1} 行请填写退货数量`);
      const unitPrice = parseMoney(row.unit_price);
      if (row.unit_price.trim() && (unitPrice === undefined || unitPrice < 0)) errors.push(`第 ${index + 1} 行单价格式不正确`);
      const frameNumbers = row.selected_frame_numbers;
      const allowedFrames = new Set(row.available_frame_numbers);
      const invalidFrame = frameNumbers.find((frameNumber) => !allowedFrames.has(frameNumber));
      if (invalidFrame) errors.push(`第 ${index + 1} 行车架号不属于该${customerLabel}：${invalidFrame}`);
      return {
        sku_id: row.sku_id,
        quantity,
        unit_price: unitPrice,
        frame_numbers: frameNumbers,
      };
    });

    if (errors.length > 0) throw new Error(errors[0]);

    return {
      business_type: businessType,
      return_at: toReturnIso(form.return_date),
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
      setValidationError(error instanceof Error ? error.message : "确认退货失败");
    }
  }

  const summary = form.items.reduce(
    (acc, row) => {
      const quantity = row.selected_frame_numbers.length;
      const unitPrice = parseMoney(row.unit_price) ?? 0;
      if (row.sku_id && Number.isInteger(quantity) && quantity > 0) {
        acc.vehicleTypes += 1;
        acc.quantity += quantity;
        acc.amount += quantity * unitPrice;
      }
      return acc;
    },
    { vehicleTypes: 0, quantity: 0, amount: 0 }
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4 py-4">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={onClose} />
      <div className="relative flex h-[88vh] w-full max-w-[1240px] flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
          <div>
            <h3 className="text-xl font-semibold text-gray-900">
              {mode === "create"
                ? `新建${moduleLabel}退货单`
                : mode === "edit"
                  ? `编辑${moduleLabel}退货单`
                  : `${moduleLabel}退货单详情`}
            </h3>
          </div>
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
                <InlineField label="退货日期">
                  <input type="date" value={form.return_date} onChange={(e) => updateForm("return_date", e.target.value)} className={compactInputClassName()} disabled={readonly} />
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
                  />
                </InlineField>
              </div>
            </section>

            {!readonly && form.customer_name.trim() ? (
              <section className="overflow-hidden rounded-2xl border border-gray-100 bg-white">
                <div className="border-b border-gray-100 px-5 py-3">
                  <h4 className="text-base font-semibold text-gray-900">可退货出库单</h4>
                </div>
                <div className="max-h-56 overflow-auto">
                  {customerOrdersQuery.isLoading ? (
                    <div className="flex items-center justify-center py-10 text-gray-400">
                      <Loader2 size={18} className="animate-spin" />
                    </div>
                  ) : customerOrders.length === 0 ? (
                    <div className="px-5 py-10 text-center text-sm text-gray-400">该{customerLabel}暂无可退货的出库单</div>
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
                <h4 className="text-base font-semibold text-gray-900">退货商品明细</h4>
              </div>
              <div className="flex-1 overflow-y-auto px-5 py-4">
                {!readonly && form.customer_name.trim() && returnableOrdersQuery.isLoading ? (
                  <div className="py-16 text-center text-gray-400">
                    <Loader2 size={18} className="mx-auto animate-spin" />
                  </div>
                ) : (
                  <div className="space-y-4">
                    {form.items.map((row, index) => {
                      const quantity = row.selected_frame_numbers.length;
                      const unitPrice = parseMoney(row.unit_price) ?? 0;
                      const lineTotal = quantity > 0 ? quantity * unitPrice : 0;
                      return (
                        <div key={row.tempId} className="overflow-hidden rounded-2xl border border-gray-200 bg-white">
                          <div className="border-b border-gray-100 bg-gray-50 px-4 py-3">
                            <div className="flex items-center justify-between gap-3">
                              <div>
                                <div className="text-sm font-semibold text-gray-900">第 {index + 1} 项退货</div>
                                <div className="mt-1 text-xs text-gray-500">原单商品锁定，直接勾选本次退货的车架号</div>
                              </div>
                              <div className="rounded-full bg-white px-3 py-1 text-xs font-medium text-gray-600 ring-1 ring-gray-200">
                                已选 {quantity} 台
                              </div>
                            </div>
                          </div>

                          <div className="grid gap-4 px-4 py-4 lg:grid-cols-[240px_1fr_110px_140px_140px]">
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">原销售商品</div>
                              <div className="flex min-h-11 items-center rounded-xl border border-gray-200 bg-gray-50 px-3 text-sm font-medium text-gray-800">
                                {row.from_label || "—"}
                              </div>
                            </div>
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">可退车架号</div>
                              <div className="min-h-[64px] rounded-xl border border-gray-200 bg-white p-3">
                                {row.available_frame_numbers.length === 0 ? (
                                  <div className="text-sm text-gray-400">暂无可退车架号</div>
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
                              <div className="flex h-11 items-center justify-center rounded-xl border border-gray-200 bg-gray-50 text-sm font-semibold text-gray-800">
                                {quantity || "—"}
                              </div>
                            </div>
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">单价</div>
                              <div className="flex h-11 items-center justify-center rounded-xl border border-gray-200 bg-gray-50 text-sm font-semibold text-gray-800">
                                ¥{row.unit_price || "0.00"}
                              </div>
                            </div>
                            <div>
                              <div className="mb-2 text-xs font-medium text-gray-500">小计</div>
                              <div className="rounded-xl border border-gray-200 bg-gray-50 px-3 py-2 text-center">
                                <div className="text-base font-semibold text-gray-900">¥{formatPrice(lineTotal)}</div>
                                <div className="mt-1 text-xs text-gray-400">{quantity > 0 ? `${quantity}台 × ${formatPrice(unitPrice)}元` : "待计算"}</div>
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
                <span>车型数：<strong className="text-gray-900">{summary.vehicleTypes}</strong></span>
                <span>总数量：<strong className="text-gray-900">{summary.quantity}</strong></span>
                <span>合计金额：<strong className="text-gray-900">¥{formatPrice(summary.amount)}</strong></span>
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
      <span className="text-[11px] font-medium text-gray-500">{label}</span>
      {children}
    </div>
  );
}

function compactInputClassName() {
  return "h-9 w-full rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-900 outline-none transition-colors placeholder:text-gray-400 focus:border-blue-400 focus:ring-2 focus:ring-blue-500/20";
}
