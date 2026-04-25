"use client";

import { useQueries } from "@tanstack/react-query";
import { useDeferredValue, useEffect, useMemo, useState, type ReactNode } from "react";
import { FileDown, Loader2, Plus, Printer, Save, Search, Trash2, X } from "lucide-react";
import { useAuth } from "@/shared/auth";
import { PortalDropdown } from "@/shared/ui";
import {
  fetchStockOutFrameOptions,
  fetchStockOutProductOptions,
} from "@/features/sales/stock-out/api/stock-out";
import {
  STOCK_OUT_FRAME_OPTIONS_KEY,
  STOCK_OUT_PRODUCT_OPTIONS_KEY,
  useStockOutVehicleOptions,
} from "@/features/sales/stock-out/hooks/useStockOutOrders";
import { useCreateCounterparty } from "@/features/partners/hooks/useCounterparties";
import type { SalesBusinessType } from "@/features/sales/lib/business";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { formatPrice } from "@/shared/lib/utils";
import type {
  StockOutMeta,
  StockOutOrderDetail,
  StockOutOrderItemInput,
  StockOutProductOption,
  StockOutType,
} from "@/features/sales/stock-out/types/stock-out";

type DialogMode = "create" | "edit" | "view";

interface DraftRow {
  tempId: string;
  vehicle_id: string;
  vehicle_label: string;
  selected_color: string;
  sku_id: string;
  quantity: string;
  unit_price: string;
  remark: string;
  frame_numbers: string[];
}

interface FormState {
  outbound_type: StockOutType;
  outbound_date: string;
  customer_name: string;
  account_id: string;
  handler_name: string;
  warehouse_name: string;
  remark: string;
  discount_amount: string;
  received_amount: string;
  items: DraftRow[];
}

interface QuickCustomerFormState {
  name: string;
  phone: string;
  address: string;
  remark: string;
}

interface StockOutOrderDialogProps {
  open: boolean;
  mode: DialogMode;
  order: StockOutOrderDetail | null;
  meta: StockOutMeta | undefined;
  businessType: SalesBusinessType;
  customerLabel: string;
  busy: boolean;
  onClose: () => void;
  onSaveDraft: (payload: DialogPayload) => Promise<StockOutOrderDetail>;
  onConfirm: (payload: DialogPayload) => Promise<StockOutOrderDetail>;
  onPrint?: () => void;
  onExport?: () => void;
}

export interface DialogPayload {
  outbound_type: StockOutType;
  outbound_at?: string;
  customer_name?: string;
  account_id?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  total_amount?: number;
  received_amount?: number;
  items: StockOutOrderItemInput[];
}

const DEFAULT_HANDLER = "";

function makeQuickCustomerForm(): QuickCustomerFormState {
  return {
    name: "",
    phone: "",
    address: "",
    remark: "",
  };
}

function makeRow(overrides?: Partial<DraftRow>): DraftRow {
  return {
    tempId: Math.random().toString(36).slice(2, 10),
    vehicle_id: "",
    vehicle_label: "",
    selected_color: "",
    sku_id: "",
    quantity: "",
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

function mapOrderToForm(
  order: StockOutOrderDetail | null,
  meta: StockOutMeta | undefined,
  businessType: SalesBusinessType
): FormState {
  if (!order) {
    return {
      outbound_type: businessType,
      outbound_date: todayString(),
      customer_name: "",
      account_id: "",
      handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
      warehouse_name: pickWarehouseName(undefined, meta?.warehouses),
      remark: "",
      discount_amount: "",
      received_amount: "",
      items: [makeRow()],
    };
  }

  const computedPayableAmount = order.items.reduce((sum, item) => sum + Number(item.line_total || 0), 0);
  const finalTotalAmount = Number(order.total_amount || 0);
  const discountAmount = Math.max(computedPayableAmount - finalTotalAmount, 0);
  const receivedAmount = Number(order.received_amount ?? order.total_amount ?? 0);

  return {
    outbound_type: order.outbound_type,
    outbound_date: toInputDate(order.outbound_at),
    customer_name: order.customer_name ?? "",
    account_id: order.account_id ?? "",
    handler_name: order.handler_name ?? meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(order.warehouse_name, meta?.warehouses),
    remark: order.remark ?? "",
    discount_amount: discountAmount > 0 ? String(discountAmount) : "",
    received_amount: String(receivedAmount),
    items: order.items.length
        ? order.items.map((item) =>
          makeRow({
            sku_id: item.sku_id,
            vehicle_id: item.vehicle_id,
            vehicle_label: item.vehicle_name,
            selected_color: item.sku_color ?? "",
            quantity: String(item.quantity),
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

function formatMoneyInput(value: number) {
  return value > 0 ? String(value) : "";
}

function parseQuantity(value: string) {
  const num = Number(value);
  return Number.isInteger(num) && num > 0 ? num : null;
}

function requiresFrameNumberTracking(vehicleCategory: string | null | undefined) {
  return vehicleCategory === "三轮车" || vehicleCategory === "两轮车";
}

function getRowQuantity(row: DraftRow, product?: StockOutProductOption | null) {
  if (requiresFrameNumberTracking(product?.vehicle_category)) {
    return row.frame_numbers.length;
  }
  if (product) {
    return parseQuantity(row.quantity) ?? 0;
  }
  return row.frame_numbers.length > 0 ? row.frame_numbers.length : parseQuantity(row.quantity) ?? 0;
}

function getFingerprint(form: FormState) {
  return JSON.stringify(form);
}

export function StockOutOrderDialog({
  open,
  mode,
  order,
  meta,
  businessType,
  customerLabel,
  busy,
  onClose,
  onSaveDraft,
  onConfirm,
  onPrint,
  onExport,
}: StockOutOrderDialogProps) {
  const { user } = useAuth();
  const currentHandlerName = user?.real_name?.trim() || meta?.handlers[0] || DEFAULT_HANDLER;
  const readOnly = mode === "view";
  const [form, setForm] = useState<FormState>(() => mapOrderToForm(order, meta, businessType));
  const [initialFingerprint, setInitialFingerprint] = useState(() =>
    getFingerprint(mapOrderToForm(order, meta, businessType))
  );
  const [validationError, setValidationError] = useState<string | null>(null);
  const [vehiclePickerRowId, setVehiclePickerRowId] = useState<string | null>(null);
  const [framePickerRowId, setFramePickerRowId] = useState<string | null>(null);
  const [quickCustomerOpen, setQuickCustomerOpen] = useState(false);
  const [quickCustomerForm, setQuickCustomerForm] = useState<QuickCustomerFormState>(() =>
    makeQuickCustomerForm()
  );
  const [quickCustomerError, setQuickCustomerError] = useState<string | null>(null);
  const [vehicleSearch, setVehicleSearch] = useState("");
  const [frameSearch, setFrameSearch] = useState("");
  const deferredVehicleSearch = useDeferredValue(vehicleSearch);
  const deferredFrameSearch = useDeferredValue(frameSearch);
  const createCounterpartyMutation = useCreateCounterparty();

  useEffect(() => {
    if (!open) return;
    const next = mapOrderToForm(order, meta, businessType);
    setForm(next);
    setInitialFingerprint(getFingerprint(next));
    setValidationError(null);
    setVehiclePickerRowId(null);
    setFramePickerRowId(null);
    setQuickCustomerOpen(false);
    setQuickCustomerForm(makeQuickCustomerForm());
    setQuickCustomerError(null);
    setVehicleSearch("");
    setFrameSearch("");
  }, [businessType, open, order, meta]);

  useEffect(() => {
    if (!open || readOnly) return;
    setForm((prev) => ({ ...prev, handler_name: currentHandlerName }));
  }, [currentHandlerName, open, readOnly]);

  const vehicleSearchQuery = useStockOutVehicleOptions(
    deferredVehicleSearch,
    open && !readOnly && Boolean(vehiclePickerRowId)
  );
  const selectedVehicleIds = useMemo(
    () => Array.from(new Set(form.items.map((item) => item.vehicle_id).filter(Boolean))),
    [form.items]
  );
  const productOptionQueries = useQueries({
    queries: selectedVehicleIds.map((vehicleId) => ({
      queryKey: [STOCK_OUT_PRODUCT_OPTIONS_KEY, vehicleId],
      queryFn: () => fetchStockOutProductOptions(vehicleId),
      enabled: open,
      staleTime: 30_000,
    })),
  });
  const productOptionsByVehicle = useMemo(() => {
    const map: Record<string, StockOutProductOption[]> = {};
    selectedVehicleIds.forEach((vehicleId, index) => {
      map[vehicleId] = productOptionQueries[index]?.data ?? [];
    });
    return map;
  }, [productOptionQueries, selectedVehicleIds]);
  useEffect(() => {
    if (!open || readOnly) return;
    setForm((prev) => {
      let changed = false;
      const nextItems = prev.items.map((row) => {
        if (!row.vehicle_id || row.sku_id) return row;
        const skuOptions = productOptionsByVehicle[row.vehicle_id] ?? [];
        if (skuOptions.length === 0) return row;
        const colorOptions = skuOptions.filter((item) => item.available !== false && item.color);
        const noColorSku = skuOptions.find((item) => item.available !== false && !item.color);
        if (colorOptions.length > 0 || !noColorSku) return row;
        changed = true;
        return {
          ...row,
          selected_color: noColorSku.color ?? "",
          sku_id: noColorSku.sku_id,
          unit_price: noColorSku.default_unit_price ?? row.unit_price,
        };
      });
      return changed ? { ...prev, items: nextItems } : prev;
    });
  }, [open, productOptionsByVehicle, readOnly]);
  const products = useMemo(
    () => Object.values(productOptionsByVehicle).flat(),
    [productOptionsByVehicle]
  );
  const productMap = useMemo(
    () => Object.fromEntries(products.map((item) => [item.sku_id, item])) as Record<string, StockOutProductOption>,
    [products]
  );
  const selectedSkuIds = useMemo(
    () => Array.from(new Set(form.items.map((item) => item.sku_id).filter(Boolean))),
    [form.items]
  );
  const frameOptionQueries = useQueries({
    queries: selectedSkuIds.map((skuId) => ({
      queryKey: [STOCK_OUT_FRAME_OPTIONS_KEY, skuId],
      queryFn: () => fetchStockOutFrameOptions(skuId),
      enabled: open && !readOnly,
      staleTime: 10_000,
    })),
  });
  const frameNumbersBySku = useMemo(() => {
    const map: Record<string, string[]> = {};
    selectedSkuIds.forEach((skuId, index) => {
      map[skuId] = frameOptionQueries[index]?.data?.available_frame_numbers ?? [];
    });
    return map;
  }, [frameOptionQueries, selectedSkuIds]);
  const activeVehicleRow = form.items.find((item) => item.tempId === vehiclePickerRowId) ?? null;
  const activeFrameRow = form.items.find((item) => item.tempId === framePickerRowId) ?? null;
  const filteredVehicleOptions = vehicleSearchQuery.data ?? [];
  const activeFrameProduct = activeFrameRow?.sku_id ? productMap[activeFrameRow.sku_id] ?? null : null;
  const activeFrameLoading =
    activeFrameRow?.sku_id != null
      ? (frameOptionQueries[selectedSkuIds.indexOf(activeFrameRow.sku_id)]?.isLoading ?? false)
      : false;
  const occupiedFrameNumbers = useMemo(() => {
    const selected = new Set<string>();
    form.items.forEach((row) => {
      if (!activeFrameRow || row.tempId === activeFrameRow.tempId) return;
      row.frame_numbers.forEach((frameNumber) => selected.add(frameNumber));
    });
    return selected;
  }, [activeFrameRow, form.items]);
  const availableFrameNumbersForActiveRow = useMemo(
    () =>
      (frameNumbersBySku[activeFrameRow?.sku_id ?? ""] ?? []).filter(
        (frameNumber) =>
          activeFrameRow?.frame_numbers.includes(frameNumber) || !occupiedFrameNumbers.has(frameNumber)
      ),
    [activeFrameRow, frameNumbersBySku, occupiedFrameNumbers]
  );
  const filteredFrameNumbers = availableFrameNumbersForActiveRow.filter((item) =>
    item.toLowerCase().includes(deferredFrameSearch.trim().toLowerCase())
  );

  if (!open) return null;

  const customerOptions = Array.from(
    new Set([...(meta?.customers ?? []), form.customer_name].filter((item): item is string => Boolean(item)))
  ).map((item) => ({
    value: item,
    label: item,
  }));
  const accountOptions = (meta?.accounts ?? []).map((item) => ({
    value: item.id,
    label: `${item.name} · ${item.account_type}`,
    searchText: `${item.name} ${item.account_type} ${item.balance}`,
  }));
  const accountMap = Object.fromEntries((meta?.accounts ?? []).map((item) => [item.id, item]));
  const warehouseOptions = buildWarehouseOptions(meta?.warehouses, form.warehouse_name);
  const dirty = getFingerprint(form) !== initialFingerprint;
  const originalAmount = form.items.reduce((sum, row) => {
    const unitPrice = Number(row.unit_price);
    if (!Number.isFinite(unitPrice)) return sum;
    return sum + getRowQuantity(row, row.sku_id ? productMap[row.sku_id] ?? null : null) * unitPrice;
  }, 0);
  const discountAmount = parseMoney(form.discount_amount) ?? 0;
  const payableAmount = Math.max(originalAmount - discountAmount, 0);
  const receivedAmount =
    readOnly && !form.received_amount
      ? payableAmount
      : parseMoney(form.received_amount) ?? payableAmount;

  function updateForm<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function updateQuickCustomerForm<K extends keyof QuickCustomerFormState>(
    key: K,
    value: QuickCustomerFormState[K]
  ) {
    setQuickCustomerForm((prev) => ({ ...prev, [key]: value }));
  }

  function updateRow(tempId: string, updater: (row: DraftRow) => DraftRow) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.tempId === tempId ? updater(row) : row)),
    }));
  }

  function handleSelectVehicle(tempId: string, vehicleId: string) {
    const vehicle = filteredVehicleOptions.find((item) => item.vehicle_id === vehicleId);
    if (!vehicle) return;

    const skuOptions = productOptionsByVehicle[vehicleId] ?? [];
    const colorOptions = skuOptions.filter((item) => item.available !== false && item.color);
    const noColorSku = skuOptions.find((item) => item.available !== false && !item.color);

    updateRow(tempId, (row) => ({
      ...row,
      vehicle_id: vehicleId,
      vehicle_label: vehicle.label,
      selected_color: colorOptions.length > 0 ? "" : noColorSku?.color ?? "",
      sku_id: colorOptions.length > 0 ? "" : noColorSku?.sku_id ?? "",
      quantity: "",
      frame_numbers: [],
      unit_price: vehicle.default_unit_price ?? "",
    }));
  }

  function handleSelectColor(tempId: string, color: string) {
    updateRow(tempId, (row) => {
      const matchedSku = (productOptionsByVehicle[row.vehicle_id] ?? []).find(
        (item) => item.available !== false && (item.color ?? "") === color
      );
      return {
        ...row,
        selected_color: color,
        sku_id: matchedSku?.sku_id ?? "",
        frame_numbers: [],
        unit_price: matchedSku?.default_unit_price ?? row.unit_price,
      };
    });
  }

  function toggleFrameNumber(tempId: string, frameNumber: string, checked: boolean) {
    setForm((prev) => {
      if (
        checked &&
        prev.items.some(
          (row) => row.tempId !== tempId && row.frame_numbers.includes(frameNumber)
        )
      ) {
        return prev;
      }
      return {
        ...prev,
        items: prev.items.map((row) =>
          row.tempId === tempId
            ? {
                ...row,
                frame_numbers: checked
                  ? row.frame_numbers.includes(frameNumber)
                    ? row.frame_numbers
                    : [...row.frame_numbers, frameNumber]
                  : row.frame_numbers.filter((item) => item !== frameNumber),
              }
            : row
        ),
      };
    });
  }

  async function handleCreateQuickCustomer() {
    const customerName = quickCustomerForm.name.trim();
    if (!customerName) {
      setQuickCustomerError("客户姓名不能为空");
      return;
    }

    try {
      setQuickCustomerError(null);
      const created = await createCounterpartyMutation.mutateAsync({
        subject_type: "个人",
        name: customerName,
        roles: ["客户"],
        phone: quickCustomerForm.phone.trim() || undefined,
        address: quickCustomerForm.address.trim() || undefined,
        remark: quickCustomerForm.remark.trim() || undefined,
        status: "启用",
      });
      setForm((prev) => ({ ...prev, customer_name: created.name }));
      setQuickCustomerForm(makeQuickCustomerForm());
      setQuickCustomerOpen(false);
    } catch (error) {
      setQuickCustomerError(error instanceof Error ? error.message : "新增客户失败");
    }
  }

  async function handleSubmit(kind: "draft" | "confirm") {
    const discountValue = parseMoney(form.discount_amount);
    if (form.discount_amount.trim() && (discountValue === undefined || discountValue < 0)) {
      setValidationError("优惠金额格式不正确");
      return;
    }
    if (discountAmount > originalAmount) {
      setValidationError("优惠金额不能大于车型售价合计");
      return;
    }
    const receivedValue = parseMoney(form.received_amount);
    if (form.received_amount.trim() && (receivedValue === undefined || receivedValue < 0)) {
      setValidationError("实付金额格式不正确");
      return;
    }
    if (receivedAmount > payableAmount) {
      setValidationError("实付金额不能大于应付金额");
      return;
    }

    const items: StockOutOrderItemInput[] = [];
    for (const row of form.items) {
      if (!row.sku_id) continue;
      const product = productMap[row.sku_id];
      const requiresFrameTracking =
        requiresFrameNumberTracking(product?.vehicle_category) || (!product && row.frame_numbers.length > 0);
      const quantity = getRowQuantity(row, product ?? null);
      if (!Number.isInteger(quantity) || quantity <= 0) {
        setValidationError(
          requiresFrameTracking
            ? "整车明细必须至少选择一个车架号"
            : "电瓶和配件明细必须填写出库数量"
        );
        return;
      }
      items.push({
        sku_id: row.sku_id,
        quantity,
        unit_price: parseMoney(row.unit_price),
        frame_numbers: requiresFrameTracking ? row.frame_numbers : [],
        remark: row.remark.trim() || undefined,
      });
    }

    if (items.length === 0) {
      setValidationError("至少需要一条出库明细");
      return;
    }

    if (kind === "confirm" && !form.customer_name.trim()) {
      setValidationError(`确认出库前必须填写${customerLabel}`);
      return;
    }

    if (kind === "confirm" && receivedAmount > 0 && !form.account_id) {
      setValidationError("确认出库前必须选择收款账户");
      return;
    }

    const payload: DialogPayload = {
      outbound_type: form.outbound_type,
      outbound_at: toOutboundIso(form.outbound_date),
      customer_name: form.customer_name.trim() || undefined,
      account_id: form.account_id || undefined,
      handler_name: form.handler_name.trim() || undefined,
      warehouse_name: form.warehouse_name.trim() || undefined,
      remark: form.remark.trim() || undefined,
      total_amount: payableAmount,
      received_amount: receivedAmount,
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

  const modeLabel = mode === "create" ? "New · 新建" : mode === "edit" ? "Edit · 编辑" : "View · 查看";
  const titleText = mode === "create" ? "新建出库单" : mode === "edit" ? "编辑出库单" : "查看出库单";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6" style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}>
      <div
        className="card-editorial flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between px-6 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <p className="label-caps mb-1">Stock Out · {modeLabel}</p>
            <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              {titleText}
            </h3>
          </div>
          <div className="flex items-center gap-2">
            {readOnly && order ? (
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

        <div className="overflow-auto px-6 py-5">
          <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-6">
            <Field label="出库类型">
              <div
                className="flex h-11 items-center px-3 text-[13px]"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                  color: "var(--color-ink)",
                }}
              >
                {form.outbound_type}
              </div>
            </Field>
            <Field label="出库日期">
              <input
                type="date"
                value={form.outbound_date}
                onChange={(e) => updateForm("outbound_date", e.target.value)}
                disabled={readOnly}
                className="input-ink w-full"
              />
            </Field>
            <Field label={customerLabel}>
              <PortalDropdown
                value={form.customer_name}
                onChange={(value) => updateForm("customer_name", value)}
                options={customerOptions}
                disabled={readOnly}
                className="w-full"
                placeholder={`选择${customerLabel}`}
                picker={{
                  title: `选择${customerLabel}`,
                  searchPlaceholder: `搜索${customerLabel}`,
                  action:
                    !readOnly && businessType === "零售"
                      ? {
                        label: "新增客户",
                        onClick: () => {
                          setQuickCustomerError(null);
                          setQuickCustomerOpen(true);
                        },
                      }
                      : undefined,
                  columns: [
                    {
                      key: "customer",
                      header: `${customerLabel}名称`,
                      render: (option) => (
                        <span className="font-medium text-[var(--color-ink)]">{option.label}</span>
                      ),
                    },
                  ],
                }}
              />
            </Field>
            <Field label="收款账户">
              <PortalDropdown
                value={form.account_id}
                onChange={(value) => updateForm("account_id", value)}
                options={accountOptions}
                disabled={readOnly}
                className="w-full"
                placeholder="选择收款账户"
                picker={{
                  title: "选择收款账户",
                  searchPlaceholder: "搜索账户名称或账户类型",
                  columns: [
                    {
                      key: "name",
                      header: "账户名称",
                      render: (option) => (
                        <span className="font-medium text-[var(--color-ink)]">
                          {accountMap[option.value]?.name ?? option.label}
                        </span>
                      ),
                    },
                    {
                      key: "type",
                      header: "账户类型",
                      render: (option) => accountMap[option.value]?.account_type ?? "—",
                    },
                    {
                      key: "balance",
                      header: "余额",
                      className: "text-right",
                      render: (option) => (
                        <span className="block text-right">
                          {accountMap[option.value]?.balance
                            ? `¥${formatPrice(accountMap[option.value].balance)}`
                            : "—"}
                        </span>
                      ),
                    },
                  ],
                }}
              />
            </Field>
            <Field label="经办人">
              <input
                value={form.handler_name}
                readOnly
                disabled
                className="input-ink w-full"
              />
            </Field>
            <Field label="仓库">
              <PortalDropdown
                value={form.warehouse_name}
                onChange={(value) => updateForm("warehouse_name", value)}
                options={warehouseOptions}
                disabled={readOnly}
                className="w-full"
                placeholder="选择仓库"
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
            </Field>
          </div>

          <div
            className="mt-6"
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
              <p className="label-caps">Items · 出库明细</p>
              {!readOnly ? (
                <button
                  onClick={() => setForm((prev) => ({ ...prev, items: [...prev.items, makeRow()] }))}
                  className="btn-outline"
                >
                  <Plus size={14} />
                  添加明细
                </button>
              ) : null}
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[1180px] text-[13px]">
                <thead style={{ backgroundColor: "var(--color-surface-muted)" }}>
                  <tr>
                    <th className="label-caps px-4 py-3 text-left">商品</th>
                    <th className="label-caps px-4 py-3 text-left">颜色</th>
                    <th className="label-caps px-4 py-3 text-left">车架号</th>
                    <th className="label-caps px-4 py-3 text-left">出库数量</th>
                    <th className="label-caps px-4 py-3 text-left">单价</th>
                    <th className="label-caps px-4 py-3 text-left">备注</th>
                    <th className="label-caps px-4 py-3 text-right">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {form.items.map((row) => {
                    const product = row.sku_id ? productMap[row.sku_id] : undefined;
                    const requiresFrameTracking = requiresFrameNumberTracking(product?.vehicle_category);
                    const rowQuantity = getRowQuantity(row, product ?? null);
                    const colorOptions =
                      (productOptionsByVehicle[row.vehicle_id] ?? []).filter(
                        (item) => item.available !== false && item.color
                      ) ?? [];
                    const rowColor = row.selected_color || "无颜色区分";
                    return (
                      <tr
                        key={row.tempId}
                        className="align-top transition-colors"
                        style={{ borderTop: "1px solid var(--color-hairline)" }}
                      >
                        <td className="px-4 py-4">
                          <button
                            type="button"
                            onClick={() => {
                              setVehiclePickerRowId(row.tempId);
                              setVehicleSearch("");
                            }}
                            disabled={readOnly}
                            className="input-ink flex w-full items-center justify-between text-left disabled:cursor-not-allowed"
                          >
                            <span style={{ color: row.vehicle_id ? "var(--color-ink)" : "var(--color-ink-faint)" }}>
                              {row.vehicle_label || "请选择商品"}
                            </span>
                          </button>
                        </td>
                        <td className="px-4 py-4">
                          {readOnly ? (
                            <div
                              className="inline-flex h-11 min-w-28 items-center px-3 text-[13px]"
                              style={{
                                borderRadius: "var(--radius-md)",
                                border: "1px solid var(--color-hairline)",
                                backgroundColor: "var(--color-surface-muted)",
                                color: "var(--color-ink)",
                              }}
                            >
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
                            <div
                              className="inline-flex h-11 min-w-28 items-center px-3 text-[13px]"
                              style={{
                                borderRadius: "var(--radius-md)",
                                border: "1px solid var(--color-hairline)",
                                color: "var(--color-ink-faint)",
                              }}
                            >
                              {row.vehicle_id ? "无颜色区分" : "请先选商品"}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-4">
                          {readOnly ? (
                            <div
                              className="flex min-h-11 w-full flex-wrap gap-1.5 px-3 py-3 text-left"
                              style={{
                                borderRadius: "var(--radius-md)",
                                border: "1px solid var(--color-hairline)",
                                backgroundColor: "var(--color-surface-muted)",
                              }}
                            >
                              {row.frame_numbers.length > 0 ? (
                                row.frame_numbers.map((frameNumber) => (
                                  <span key={frameNumber} className="pill pill-accent font-mono tabular-nums">
                                    {frameNumber}
                                  </span>
                                ))
                              ) : !requiresFrameTracking ? (
                                <span className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>无需车架号</span>
                              ) : (
                                <span className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>无车架号</span>
                              )}
                            </div>
                          ) : requiresFrameTracking && product && (frameNumbersBySku[row.sku_id] ?? []).length > 0 ? (
                            <button
                              type="button"
                              onClick={() => {
                                setFramePickerRowId(row.tempId);
                                setFrameSearch("");
                              }}
                              disabled={readOnly}
                              className="flex min-h-11 w-full items-start justify-between px-3 py-3 text-left transition-colors disabled:cursor-not-allowed"
                              style={{
                                borderRadius: "var(--radius-md)",
                                border: "1px solid var(--color-hairline)",
                                backgroundColor: "var(--color-surface)",
                              }}
                              onMouseEnter={(e) =>
                                (e.currentTarget.style.backgroundColor = "var(--color-surface-muted)")
                              }
                              onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "var(--color-surface)")}
                            >
                              <div className="min-w-0">
                                {row.frame_numbers.length > 0 ? (
                                  <div className="flex flex-wrap gap-1.5">
                                    {row.frame_numbers.slice(0, 3).map((frameNumber) => (
                                      <span key={frameNumber} className="pill pill-accent font-mono tabular-nums">
                                        {frameNumber}
                                      </span>
                                    ))}
                                    {row.frame_numbers.length > 3 ? (
                                      <span className="pill font-mono tabular-nums">
                                        +{row.frame_numbers.length - 3}
                                      </span>
                                    ) : null}
                                  </div>
                                ) : (
                                  <span className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                                    请选择车架号
                                  </span>
                                )}
                              </div>
                            </button>
                          ) : !requiresFrameTracking && row.sku_id ? (
                            <div
                              className="px-3 py-4 text-[11.5px]"
                              style={{
                                borderRadius: "var(--radius-md)",
                                border: "1px dashed var(--color-hairline)",
                                color: "var(--color-ink-faint)",
                              }}
                            >
                              当前商品无需车架号，直接填写数量出库
                            </div>
                          ) : (
                            <div
                              className="px-3 py-4 text-[11.5px]"
                              style={{
                                borderRadius: "var(--radius-md)",
                                border: "1px dashed var(--color-hairline)",
                                color: "var(--color-ink-faint)",
                              }}
                            >
                              {row.sku_id ? "暂无可选车架号" : "请先选择商品"}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-4">
                          {readOnly || requiresFrameTracking ? (
                            <div
                              className="inline-flex h-11 min-w-20 items-center px-3 text-[13px] font-mono tabular-nums"
                              style={{
                                borderRadius: "var(--radius-md)",
                                border: "1px solid var(--color-hairline)",
                                color: "var(--color-ink)",
                              }}
                            >
                              {rowQuantity}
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
                              className="input-ink w-24 font-mono tabular-nums"
                              placeholder="数量"
                            />
                          )}
                        </td>
                        <td className="px-4 py-4">
                          <div
                            className="inline-flex h-11 w-32 items-center px-3 text-[13px] font-mono tabular-nums"
                            style={{
                              borderRadius: "var(--radius-md)",
                              border: "1px solid var(--color-hairline)",
                              backgroundColor: "var(--color-surface-muted)",
                              color: "var(--color-ink)",
                            }}
                          >
                            {row.unit_price ? formatPrice(Number(row.unit_price)) : "—"}
                          </div>
                        </td>
                        <td className="px-4 py-4">
                          <input
                            value={row.remark}
                            onChange={(e) =>
                              updateRow(row.tempId, (current) => ({ ...current, remark: e.target.value }))
                            }
                            disabled={readOnly}
                            className="input-ink w-full"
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
                              className="btn-ghost p-2"
                              style={{ color: "var(--color-danger)" }}
                            >
                              <Trash2 size={15} />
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

          <div
            className="mt-4 flex items-center justify-between px-5 py-4"
            style={{
              borderRadius: "var(--radius-lg)",
              border: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface-muted)",
            }}
          >
            <div className="w-full space-y-3">
              <div className="grid gap-3 md:grid-cols-3">
                <AmountField label="应付金额" helper={`原始售价合计 ${formatPrice(originalAmount)}`}>
                  <div
                    className="flex h-11 items-center justify-end px-3 text-[13px] font-mono tabular-nums"
                    style={{
                      borderRadius: "var(--radius-md)",
                      border: "1px solid var(--color-hairline)",
                      backgroundColor: "var(--color-surface)",
                      color: "var(--color-ink)",
                    }}
                  >
                    {formatPrice(payableAmount)}
                  </div>
                </AmountField>
                <AmountField label="优惠金额" helper="填写让利金额">
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    value={form.discount_amount}
                    onChange={(e) => updateForm("discount_amount", e.target.value)}
                    disabled={readOnly}
                    placeholder="0"
                    className="input-ink w-full text-right font-mono tabular-nums"
                  />
                </AmountField>
                <AmountField label="实付金额" helper="本次实际已收">
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    value={readOnly ? String(receivedAmount) : form.received_amount}
                    onChange={(e) => updateForm("received_amount", e.target.value)}
                    disabled={readOnly}
                    placeholder={formatMoneyInput(payableAmount)}
                    className="input-ink w-full text-right font-mono tabular-nums"
                  />
                </AmountField>
              </div>
              {!readOnly ? (
                <div className="text-right text-[11.5px]" style={{ color: "var(--color-ink-faint)" }}>
                  应付金额会随优惠自动扣减；实付金额大于 0 时需要选择收款账户，少付部分会自动记为欠款。
                </div>
              ) : null}
            </div>
          </div>

          {validationError ? (
            <div
              className="mt-4 px-4 py-3 text-[12.5px]"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px solid var(--color-danger)",
                backgroundColor: "var(--color-danger-wash)",
                color: "var(--color-danger)",
              }}
            >
              {validationError}
            </div>
          ) : null}
        </div>

        <div
          className="flex items-center justify-between px-6 py-4"
          style={{
            borderTop: "1px solid var(--color-hairline)",
            backgroundColor: "var(--color-surface-muted)",
          }}
        >
          <div className="text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
            {order ? (
              <>
                <span className="label-caps mr-2">单号</span>
                <span className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                  {order.order_no}
                </span>
              </>
            ) : (
              "新建后将自动生成出库单号"
            )}
          </div>
          <div className="flex items-center gap-3">
            <button onClick={onClose} className="btn-outline">
              关闭
            </button>
            {!readOnly ? (
              <button
                onClick={() => void handleSubmit("draft")}
                disabled={busy || !dirty}
                className="btn-outline disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                保存草稿
              </button>
            ) : null}
            {!readOnly ? (
              <button
                onClick={() => void handleSubmit("confirm")}
                disabled={busy}
                className="btn-ink disabled:cursor-not-allowed disabled:opacity-60"
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : null}
                确认出库
              </button>
            ) : null}
          </div>
        </div>
      </div>

      {vehiclePickerRowId ? (
        <PickerModal title="选择商品" onClose={() => setVehiclePickerRowId(null)}>
          <SearchInput
            value={vehicleSearch}
            onChange={setVehicleSearch}
            placeholder="搜索商品、品牌、分类"
          />
          <div
            className="mt-4 max-h-[52vh] overflow-auto"
            style={{
              borderRadius: "var(--radius-lg)",
              border: "1px solid var(--color-hairline)",
            }}
          >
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
                  className="flex w-full items-start justify-between px-4 py-3 text-left transition-colors disabled:cursor-not-allowed"
                  style={{ borderBottom: "1px solid var(--color-hairline)" }}
                  onMouseEnter={(e) =>
                    !item.available === false &&
                    (e.currentTarget.style.backgroundColor = "var(--color-surface-muted)")
                  }
                  onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "transparent")}
                >
                  <div className="text-[13px]" style={{ color: "var(--color-ink)" }}>
                    {item.label}
                  </div>
                  {item.available === false ? (
                    <span className="ml-3 text-[11px]" style={{ color: "var(--color-danger)" }}>
                      {item.unavailable_reason}
                    </span>
                  ) : null}
                </button>
              ))
            ) : (
              <EmptyState text={vehicleSearchQuery.isFetching ? "商品加载中..." : "没有匹配的商品"} />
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
            <div className="mt-3 text-[11.5px]" style={{ color: "var(--color-ink-muted)" }}>
              当前款式：
              <span style={{ color: "var(--color-ink)" }}>{activeFrameProduct.label}</span>
              ，可选{" "}
              <span className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                {availableFrameNumbersForActiveRow.length}
              </span>{" "}
              台
            </div>
          ) : null}
          <div
            className="mt-4 max-h-[52vh] overflow-auto"
            style={{
              borderRadius: "var(--radius-lg)",
              border: "1px solid var(--color-hairline)",
            }}
          >
            {activeFrameRow && filteredFrameNumbers.length > 0 ? (
              filteredFrameNumbers.map((frameNumber) => {
                const checked = activeFrameRow.frame_numbers.includes(frameNumber);
                return (
                  <label
                    key={frameNumber}
                    className="flex cursor-pointer items-center gap-3 px-4 py-3 transition-colors"
                    style={{ borderBottom: "1px solid var(--color-hairline)" }}
                    onMouseEnter={(e) =>
                      (e.currentTarget.style.backgroundColor = "var(--color-surface-muted)")
                    }
                    onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "transparent")}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(e) => toggleFrameNumber(activeFrameRow.tempId, frameNumber, e.target.checked)}
                      className="h-4 w-4"
                      style={{ accentColor: "var(--color-ink)" }}
                    />
                    <span className="text-[13px] font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                      {frameNumber}
                    </span>
                  </label>
                );
              })
            ) : (
              <EmptyState
                text={
                  activeFrameLoading
                    ? "车架号加载中..."
                    : activeFrameProduct
                      ? "没有匹配的车架号"
                      : "请先选择颜色款式"
                }
              />
            )}
          </div>
          <div className="mt-4 flex justify-end">
            <button type="button" onClick={() => setFramePickerRowId(null)} className="btn-ink">
              完成选择
            </button>
          </div>
        </PickerModal>
      ) : null}

      {quickCustomerOpen ? (
        <PickerModal
          title="新增客户"
          onClose={() => {
            if (createCounterpartyMutation.isPending) return;
            setQuickCustomerOpen(false);
            setQuickCustomerError(null);
          }}
        >
          <div className="space-y-4">
            <div
              className="px-4 py-3 text-[12.5px]"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px solid var(--color-accent)",
                backgroundColor: "var(--color-accent-wash)",
                color: "var(--color-accent)",
              }}
            >
              将直接新增到“往来客户管理”，固定为“个人 / 客户 / 启用”。
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <InlineField label="客户姓名">
                <input
                  value={quickCustomerForm.name}
                  onChange={(e) => updateQuickCustomerForm("name", e.target.value)}
                  placeholder="请输入客户姓名"
                  className="input-ink w-full"
                />
              </InlineField>
              <InlineField label="手机号">
                <input
                  value={quickCustomerForm.phone}
                  onChange={(e) => updateQuickCustomerForm("phone", e.target.value)}
                  placeholder="选填"
                  className="input-ink w-full"
                />
              </InlineField>
            </div>
            <InlineField label="地址">
              <input
                value={quickCustomerForm.address}
                onChange={(e) => updateQuickCustomerForm("address", e.target.value)}
                placeholder="选填"
                className="input-ink w-full"
              />
            </InlineField>
            <InlineField label="备注">
              <textarea
                value={quickCustomerForm.remark}
                onChange={(e) => updateQuickCustomerForm("remark", e.target.value)}
                placeholder="选填"
                rows={3}
                className="input-ink w-full"
                style={{ height: "auto", padding: "10px 12px" }}
              />
            </InlineField>
            {quickCustomerError ? (
              <div
                className="px-4 py-3 text-[12.5px]"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-danger)",
                  backgroundColor: "var(--color-danger-wash)",
                  color: "var(--color-danger)",
                }}
              >
                {quickCustomerError}
              </div>
            ) : null}
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => {
                  setQuickCustomerOpen(false);
                  setQuickCustomerError(null);
                }}
                disabled={createCounterpartyMutation.isPending}
                className="btn-outline disabled:opacity-60"
              >
                取消
              </button>
              <button
                type="button"
                onClick={() => void handleCreateQuickCustomer()}
                disabled={createCounterpartyMutation.isPending}
                className="btn-ink disabled:opacity-60"
              >
                {createCounterpartyMutation.isPending ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <Plus size={14} />
                )}
                保存并选中
              </button>
            </div>
          </div>
        </PickerModal>
      ) : null}
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
    </div>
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
    <div className="fixed inset-0 z-[60] overflow-y-auto px-4 py-6" style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}>
      <div className="flex min-h-full items-center justify-center">
        <div
          className="card-editorial w-full max-w-2xl animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-center justify-between px-6 py-4"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <h4 className="font-display text-[18px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              {title}
            </h4>
            <button
              type="button"
              onClick={onClose}
              className="btn-ghost p-2"
              style={{ color: "var(--color-ink-muted)" }}
              aria-label="关闭"
            >
              <X size={16} />
            </button>
          </div>
          <div className="max-h-[calc(92vh-80px)] overflow-auto px-6 py-5">{children}</div>
        </div>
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
      <Search
        size={14}
        className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
        style={{ color: "var(--color-ink-faint)" }}
      />
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="input-ink w-full pl-9"
      />
    </div>
  );
}

function EmptyState({ text }: { text: string }) {
  return (
    <div className="px-4 py-12 text-center text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
      {text}
    </div>
  );
}

function InlineField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}

function AmountField({
  label,
  helper,
  children,
}: {
  label: string;
  helper: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="label-caps">{label}</span>
        <span className="text-[11px]" style={{ color: "var(--color-ink-faint)" }}>{helper}</span>
      </div>
      {children}
    </div>
  );
}
