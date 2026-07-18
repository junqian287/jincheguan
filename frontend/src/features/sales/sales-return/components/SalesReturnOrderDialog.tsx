"use client";

import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, ArchiveX, FileDown, Loader2, Plus, Printer, Save } from "lucide-react";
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
} from "@/shared/ui";
import { fetchCounterparties } from "@/features/partners/api/counterparties";
import { CounterpartyQuickCreateDialog } from "@/features/partners";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import {
  SALES_BUSINESS_TYPE_OPTIONS,
  matchesCounterpartyForBusiness,
  type SalesBusinessType,
} from "@/features/sales/lib/business";
import {
  fetchSalesExchangeOrders,
  getSalesExchangeOrder,
} from "@/features/sales/sales-exchange/api/sales-exchange";
import { useSalesReturnReturnableOrders } from "@/features/sales/sales-return/hooks/useSalesReturnOrders";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { applyCurrentHandlerName } from "@/shared/orders/handlerName";
import { cn, formatPrice } from "@/shared/lib/utils";
import type {
  SalesReturnMeta,
  SalesReturnOrderDetail,
  SalesReturnOrderItemInput,
  SalesReturnSourceOrderOption,
  SalesReturnSourceOrderType,
} from "@/features/sales/sales-return/types/sales-return";
import type { SalesExchangeOrderDetail } from "@/features/sales/sales-exchange/types/sales-exchange";
import type { CounterpartyRole } from "@/features/partners/types/counterparty";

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
  source_order_type?: SalesReturnSourceOrderType;
  source_order_id?: string;
  source_order_no?: string;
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
  presentation?: OrderDialogPresentation;
  onReset?: () => void;
  onBusinessTypeChange?: (businessType: SalesBusinessType) => void;
  onClose: () => void;
  onSaveDraft: (payload: SalesReturnDialogPayload) => Promise<void>;
  onConfirm: (payload: SalesReturnDialogPayload) => Promise<void>;
  onVoid?: () => Promise<void>;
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
  presentation = "dialog",
  onReset,
  onBusinessTypeChange,
  onClose,
  onSaveDraft,
  onConfirm,
  onVoid,
  onPrint,
  onExport,
}: SalesReturnOrderDialogProps) {
  const { user } = useAuth();
  const canCreateCounterparty = hasPermission(user, "counterparties.manage");
  const quickCounterpartyRole: CounterpartyRole = businessType === "批发" ? "经销商" : "客户";
  const currentHandlerName = user?.real_name?.trim() || meta?.handlers[0] || DEFAULT_HANDLER;
  const readonly = mode === "view";
  const isPageMode = presentation === "page";
  const handleReset = onReset ?? onClose;
  const currentHandlerNameRef = useRef(currentHandlerName);
  const [form, setForm] = useState<FormState>(() =>
    applyCurrentHandlerName(mapOrderToForm(order, meta), currentHandlerName, readonly)
  );
  const [validationError, setValidationError] = useState<string | null>(null);
  const [customerQuery, setCustomerQuery] = useState("");
  const [customerDropdownOpen, setCustomerDropdownOpen] = useState(false);
  const [quickCounterpartyOpen, setQuickCounterpartyOpen] = useState(false);
  const [quickCounterpartyInitialName, setQuickCounterpartyInitialName] = useState("");
  const [selectedStockOutOrderId, setSelectedStockOutOrderId] = useState<string | null>(null);
  const [selectedSourceType, setSelectedSourceType] = useState<SalesReturnSourceOrderType>("stock_out");
  const [selectedSalesExchangeOrderId, setSelectedSalesExchangeOrderId] = useState<string | null>(null);
  const customerBoxRef = useRef<HTMLDivElement>(null);
  const deferredCustomerQuery = useDeferredValue(customerQuery);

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
    setCustomerQuery(order?.customer_name ?? "");
    setCustomerDropdownOpen(false);
    setQuickCounterpartyOpen(false);
    setQuickCounterpartyInitialName("");
    setSelectedSourceType(order?.source_order_type ?? "stock_out");
    setSelectedStockOutOrderId(order?.source_order_type === "sales_exchange" ? null : order?.source_stock_out_order_id ?? null);
    setSelectedSalesExchangeOrderId(order?.source_order_type === "sales_exchange" ? order.source_order_id : null);
  }, [open, order, meta, readonly]);

  useEffect(() => {
    if (!open || readonly) return;
    setForm((prev) => applyCurrentHandlerName(prev, currentHandlerName, readonly));
  }, [currentHandlerName, open, readonly]);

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
    !readonly && selectedSourceType === "stock_out" && form.customer_name.trim()
      ? form.customer_name.trim()
      : undefined,
    businessType
  );
  const customerOrdersQuery = {
    isLoading: returnableOrdersQuery.isLoading,
    data: returnableOrdersQuery.data ?? [],
  };
  const salesExchangeOrdersQuery = useQuery({
    queryKey: ["salesReturnSourceSalesExchangeOrders", businessType, form.customer_name.trim()],
    enabled: open && !readonly && selectedSourceType === "sales_exchange" && Boolean(form.customer_name.trim()),
    queryFn: () =>
      fetchSalesExchangeOrders(
        {
          status: "已完成",
          customer_name: form.customer_name.trim(),
          limit: 200,
        },
        businessType
      ),
    staleTime: 10_000,
  });
  const selectedSalesExchangeDetailQuery = useQuery({
    queryKey: ["salesReturnSelectedSalesExchange", selectedSalesExchangeOrderId],
    enabled: open && !readonly && selectedSourceType === "sales_exchange" && Boolean(selectedSalesExchangeOrderId),
    queryFn: () => getSalesExchangeOrder(selectedSalesExchangeOrderId as string),
    staleTime: 10_000,
  });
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
  const salesExchangeOrders = useMemo(
    () => salesExchangeOrdersQuery.data?.items ?? [],
    [salesExchangeOrdersQuery.data?.items]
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

  function buildRowsFromSalesExchange(orderDetail: SalesExchangeOrderDetail) {
    const nextRows = orderDetail.items
      .map((item) => {
        if (item.to_frame_numbers.length === 0) return null;
        return makeRow({
          from_label: item.to_sku_color ? `${item.to_vehicle_name} · ${item.to_sku_color}` : item.to_vehicle_name,
          vehicle_id: item.to_vehicle_id,
          selected_color: item.to_sku_color ?? "",
          sku_id: item.to_sku_id,
          available_frame_numbers: item.to_frame_numbers,
          selected_frame_numbers: item.to_frame_numbers,
          unit_price: item.difference_amount,
        });
      })
      .filter((row): row is DraftRow => Boolean(row));
    return nextRows.length > 0 ? nextRows : [makeRow()];
  }

  useEffect(() => {
    if (readonly || selectedSourceType !== "stock_out" || !selectedCustomerOrder) return;
    setForm((prev) => ({
      ...prev,
      items: buildRowsFromSourceOrder(selectedCustomerOrder),
    }));
    setValidationError(null);
  }, [readonly, selectedCustomerOrder, selectedSourceType]);

  useEffect(() => {
    if (readonly || selectedSourceType !== "sales_exchange" || !selectedSalesExchangeDetailQuery.data) return;
    setForm((prev) => ({
      ...prev,
      items: buildRowsFromSalesExchange(selectedSalesExchangeDetailQuery.data),
    }));
    setValidationError(null);
  }, [readonly, selectedSalesExchangeDetailQuery.data, selectedSourceType]);

  useEffect(() => {
    if (readonly || selectedSourceType !== "stock_out" || !selectedStockOutOrderId) return;
    if (customerOrders.some((item) => item.id === selectedStockOutOrderId)) return;
    setSelectedStockOutOrderId(null);
    setForm((prev) => ({ ...prev, items: [makeRow()] }));
  }, [customerOrders, readonly, selectedSourceType, selectedStockOutOrderId]);

  useEffect(() => {
    if (!open) return undefined;

    const sourceOrder = customerOrders.find((item) => item.id === selectedStockOutOrderId) ?? null;
    const sourceExchange = salesExchangeOrders.find((item) => item.id === selectedSalesExchangeOrderId) ?? null;
    return setAssistantPageContextOverride({
      resource_type: order?.id ? "sales_return_order" : "sales_return_form",
      resource_id: order?.id ?? null,
      filters: {
        order_id: order?.id ?? null,
        order_no: order?.order_no ?? null,
        business_type: businessType,
        customer_name: form.customer_name.trim() || null,
        warehouse_name: form.warehouse_name.trim() || null,
        handler_name: form.handler_name.trim() || null,
        remark: form.remark.trim() || null,
        source_order_type: selectedSourceType,
        source_order_id:
          selectedSourceType === "sales_exchange"
            ? selectedSalesExchangeOrderId ?? order?.source_order_id ?? null
            : selectedStockOutOrderId ?? order?.source_order_id ?? order?.source_stock_out_order_id ?? null,
        source_order_no:
          selectedSourceType === "sales_exchange"
            ? sourceExchange?.order_no ?? order?.source_order_no ?? null
            : sourceOrder?.order_no ?? order?.source_order_no ?? order?.source_stock_out_order_no ?? null,
        source_stock_out_order_id: selectedStockOutOrderId ?? order?.source_stock_out_order_id ?? null,
        source_stock_out_order_no: sourceOrder?.order_no ?? order?.source_stock_out_order_no ?? null,
        sales_return_form_items: form.items
          .map((row) => {
            const frameNumbers = row.selected_frame_numbers;
            return {
              sku_id: row.sku_id || null,
              product_query: row.from_label || null,
              color: row.selected_color || null,
              quantity: frameNumbers.length > 0 ? frameNumbers.length : null,
              unit_price: parseMoney(row.unit_price) ?? null,
              frame_numbers: frameNumbers,
            };
          })
          .filter((item) => item.sku_id || item.product_query || item.frame_numbers.length > 0),
      },
    });
  }, [
    businessType,
    customerOrders,
    form,
    open,
    order?.id,
    order?.order_no,
    order?.source_stock_out_order_id,
    order?.source_stock_out_order_no,
    order?.source_order_id,
    order?.source_order_no,
    salesExchangeOrders,
    selectedSalesExchangeOrderId,
    selectedSourceType,
    selectedStockOutOrderId,
  ]);

  if (!open) return null;

  function updateForm<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleBusinessTypeSelect(value: string) {
    const nextBusinessType: SalesBusinessType = value === "批发" ? "批发" : "零售";
    if (nextBusinessType === businessType) return;
    onBusinessTypeChange?.(nextBusinessType);
  }

  function updateRow(tempId: string, updater: (row: DraftRow) => DraftRow) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.tempId === tempId ? updater(row) : row)),
    }));
  }

  function handleSelectStockOutOrder(orderSummary: SalesReturnSourceOrderOption) {
    setSelectedStockOutOrderId(orderSummary.id);
    setSelectedSalesExchangeOrderId(null);
    setValidationError(null);
  }

  function handleSelectSalesExchangeOrder(orderId: string) {
    setSelectedSalesExchangeOrderId(orderId);
    setSelectedStockOutOrderId(null);
    setValidationError(null);
  }

  function handleSourceTypeChange(value: string) {
    const nextType: SalesReturnSourceOrderType = value === "sales_exchange" ? "sales_exchange" : "stock_out";
    setSelectedSourceType(nextType);
    setSelectedStockOutOrderId(null);
    setSelectedSalesExchangeOrderId(null);
    setForm((prev) => ({ ...prev, items: [makeRow()] }));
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

  function handleOpenQuickCounterparty(searchInput: string) {
    setQuickCounterpartyInitialName(searchInput);
    setCustomerDropdownOpen(false);
    setQuickCounterpartyOpen(true);
  }

  function handleCounterpartyCreated(counterpartyName: string) {
    setCustomerQuery(counterpartyName);
    setSelectedStockOutOrderId(null);
    setSelectedSalesExchangeOrderId(null);
    setForm((prev) => ({
      ...prev,
      customer_name: counterpartyName,
      items: [makeRow()],
    }));
    setValidationError(null);
  }

  function buildPayload(): SalesReturnDialogPayload {
    const errors: string[] = [];
    const cleanedRows = form.items.filter(rowHasContent);
    if (!form.return_date) errors.push("请选择退货日期");
    if (!form.customer_name.trim()) errors.push(`请填写${customerLabel}`);
    const selectedSourceOrderId =
      selectedSourceType === "sales_exchange" ? selectedSalesExchangeOrderId : selectedStockOutOrderId;
    if (!readonly && !order && !selectedSourceOrderId) {
      errors.push(selectedSourceType === "sales_exchange" ? "请先选择销售换货单" : "请先选择销售出库单");
    }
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
    const sourceOrder =
      selectedSourceType === "sales_exchange"
        ? salesExchangeOrders.find((item) => item.id === selectedSalesExchangeOrderId)
        : customerOrders.find((item) => item.id === selectedStockOutOrderId);

    return {
      business_type: businessType,
      return_at: toReturnIso(form.return_date),
      source_order_type: selectedSourceType,
      source_order_id:
        selectedSourceType === "sales_exchange"
          ? selectedSalesExchangeOrderId ?? order?.source_order_id ?? undefined
          : selectedStockOutOrderId ?? order?.source_order_id ?? order?.source_stock_out_order_id ?? undefined,
      source_order_no: sourceOrder?.order_no ?? order?.source_order_no ?? order?.source_stock_out_order_no ?? undefined,
      source_stock_out_order_id:
        selectedSourceType === "stock_out"
          ? selectedStockOutOrderId ?? order?.source_stock_out_order_id ?? undefined
          : undefined,
      source_stock_out_order_no:
        selectedSourceType === "stock_out"
          ? sourceOrder?.order_no ?? order?.source_stock_out_order_no ?? undefined
          : undefined,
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
          `确认${moduleLabel}退货？`,
          `来源单：${payload.source_order_no || payload.source_order_id}`,
          `库存影响：退回 ${summary.quantity} 台到 ${form.warehouse_name}`,
          `财务影响：生成应退 ¥${formatPrice(summary.amount)}`,
          `车架号：${frameNumbers.join("、")}`,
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
        `确认作废${moduleLabel}退货单 ${order.order_no}？`,
        "系统会反向恢复库存、单车状态，并冲销关联财务记录。",
        "如果车架号已经发生后续流转，后端会拒绝作废。",
      ].join("\n")
    );
    if (!ok) return;
    await onVoid();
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

  const titleText =
    mode === "create"
      ? `新建${moduleLabel}退货单`
      : mode === "edit"
        ? `编辑${moduleLabel}退货单`
        : `${moduleLabel}退货单详情`;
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
              <div className="grid grid-cols-1 gap-2 md:grid-cols-[140px_150px_150px_240px_180px_220px] md:items-end">
                <OrderDialogField label="业务类型">
                  <PortalDropdown
                    value={businessType}
                    onChange={handleBusinessTypeSelect}
                    options={SALES_BUSINESS_TYPE_OPTIONS}
                    className={compactInputClassName()}
                    disabled={readonly || mode !== "create" || !onBusinessTypeChange}
                  />
                </OrderDialogField>
                <OrderDialogField label="退货日期">
                  <input type="date" value={form.return_date} onChange={(e) => updateForm("return_date", e.target.value)} className={compactInputClassName()} disabled={readonly} />
                </OrderDialogField>
                <OrderDialogField label="来源类型">
                  <PortalDropdown
                    value={selectedSourceType}
                    onChange={handleSourceTypeChange}
                    options={[
                      { value: "stock_out", label: "原出库单" },
                      { value: "sales_exchange", label: "销售换货单" },
                    ]}
                    className={compactInputClassName()}
                    disabled={readonly}
                  />
                </OrderDialogField>
                <OrderDialogField label={customerLabel}>
                  <div ref={customerBoxRef} className="relative">
                    <input
                      value={customerQuery}
                      onChange={(e) => {
                        const nextCustomer = e.target.value;
                        setCustomerQuery(nextCustomer);
                        setCustomerDropdownOpen(true);
                        setSelectedStockOutOrderId(null);
                        setSelectedSalesExchangeOrderId(null);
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
                      placeholder={`搜索${customerLabel}名称`}
                    />
                    {!readonly && customerDropdownOpen ? (
                      <div
                        className="absolute left-0 right-0 top-[calc(100%+4px)] z-20 overflow-hidden"
                        style={{
                          borderRadius: "var(--radius-md)",
                          border: "1px solid var(--color-hairline)",
                          backgroundColor: "var(--color-surface)",
                          boxShadow: "var(--shadow-lg)",
                        }}
                      >
                        {customerSearchQuery.isLoading ? (
                          <div className="px-3 py-2 text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                            搜索中...
                          </div>
                        ) : filteredCustomerOptions.length > 0 ? (
                          filteredCustomerOptions.map((option) => (
                            <button
                              key={option.value}
                              type="button"
                              onMouseDown={() => {
                                setCustomerQuery(option.label);
                                setCustomerDropdownOpen(false);
                                setSelectedStockOutOrderId(null);
                                setSelectedSalesExchangeOrderId(null);
                                setForm((prev) => ({
                                  ...prev,
                                  customer_name: option.value,
                                  items: [makeRow()],
                                }));
                                setValidationError(null);
                              }}
                              className="block w-full px-3 py-2 text-left text-[13px] transition-colors"
                              style={{ color: "var(--color-ink)" }}
                              onMouseEnter={(e) =>
                                (e.currentTarget.style.backgroundColor = "var(--color-surface-muted)")
                              }
                              onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "transparent")}
                            >
                              {option.label}
                            </button>
                          ))
                        ) : (
                          <div className="px-3 py-2 text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                            搜不到{customerLabel}
                          </div>
                        )}
                        {canCreateCounterparty ? (
                          <button
                            type="button"
                            onMouseDown={(event) => {
                              event.preventDefault();
                              handleOpenQuickCounterparty(customerQuery);
                            }}
                            className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] transition-colors"
                            style={{
                              borderTop: "1px solid var(--color-hairline)",
                              color: "var(--color-ink)",
                            }}
                          >
                            <Plus size={14} />
                            新增{customerLabel}
                          </button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                </OrderDialogField>
                <OrderDialogField label="经办人">
                  <input value={form.handler_name} readOnly className={compactInputClassName()} disabled />
                </OrderDialogField>
                <OrderDialogField label="仓库">
                  <PortalDropdown
                    value={form.warehouse_name}
                    onChange={(value) => updateForm("warehouse_name", value)}
                    options={buildWarehouseOptions(meta?.warehouses, form.warehouse_name)}
                    placeholder="选择仓库"
                    className={compactInputClassName()}
                    disabled={readonly}
                  />
                </OrderDialogField>
              </div>
            </OrderDialogInfoSection>

            {!readonly && form.customer_name.trim() ? (
              <section
                className="overflow-hidden"
                style={{
                  borderRadius: "var(--radius-lg)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface)",
                }}
              >
                <div className="px-5 py-3" style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                  <p className="label-caps">
                    {selectedSourceType === "sales_exchange" ? "可退货销售换货单" : "可退货出库单"}
                  </p>
                </div>
                <div className="max-h-56 overflow-auto">
                  {selectedSourceType === "sales_exchange" ? (
                    salesExchangeOrdersQuery.isLoading ? (
                      <div className="flex items-center justify-center py-10" style={{ color: "var(--color-ink-faint)" }}>
                        <Loader2 size={16} className="animate-spin" />
                      </div>
                    ) : salesExchangeOrders.length === 0 ? (
                      <div className="px-5 py-10 text-center text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                        该{customerLabel}暂无可退货的销售换货单
                      </div>
                    ) : (
                      <table className="order-line-table w-full min-w-[760px] text-[13px]">
                        <thead>
                          <tr>
                            <th className="px-5 py-3 text-left label-caps">换货单号</th>
                            <th className="px-4 py-3 text-left label-caps">换货时间</th>
                            <th className="px-4 py-3 text-center label-caps">总数量</th>
                            <th className="px-4 py-3 text-right label-caps">补退差额</th>
                          </tr>
                        </thead>
                        <tbody>
                          {salesExchangeOrders.map((exchangeOrder) => {
                            const isSelected = selectedSalesExchangeOrderId === exchangeOrder.id;
                            return (
                              <tr
                                key={exchangeOrder.id}
                                onClick={() => handleSelectSalesExchangeOrder(exchangeOrder.id)}
                                className="order-line-row cursor-pointer transition-colors"
                                style={{
                                  borderTop: "1px solid var(--color-hairline)",
                                  backgroundColor: isSelected ? "var(--color-accent-wash)" : "transparent",
                                }}
                              >
                                <td className="px-5 py-3 font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                                  {exchangeOrder.order_no}
                                </td>
                                <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
                                  {new Date(exchangeOrder.exchange_at).toLocaleString("zh-CN")}
                                </td>
                                <td className="px-4 py-3 text-center font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                                  {exchangeOrder.total_quantity}
                                </td>
                                <td className="px-4 py-3 text-right font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                                  ¥{formatPrice(exchangeOrder.total_difference_amount)}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    )
                  ) : customerOrdersQuery.isLoading ? (
                    <div className="flex items-center justify-center py-10" style={{ color: "var(--color-ink-faint)" }}>
                      <Loader2 size={16} className="animate-spin" />
                    </div>
                  ) : customerOrders.length === 0 ? (
                    <div className="px-5 py-10 text-center text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                      该{customerLabel}暂无可退货的出库单
                    </div>
                  ) : (
                    <table className="order-line-table w-full min-w-[720px] text-[13px]">
                      <thead>
                        <tr>
                          <th className="px-5 py-3 text-left label-caps">单据编号</th>
                          <th className="px-4 py-3 text-left label-caps">出库时间</th>
                          <th className="px-4 py-3 text-center label-caps">总数量</th>
                          <th className="px-4 py-3 text-right label-caps">总金额</th>
                        </tr>
                      </thead>
                      <tbody>
                        {customerOrders.map((stockOutOrder) => {
                          const isSelected = selectedStockOutOrderId === stockOutOrder.id;
                          return (
                            <tr
                              key={stockOutOrder.id}
                              onClick={() => handleSelectStockOutOrder(stockOutOrder)}
                              className="order-line-row cursor-pointer transition-colors"
                              style={{
                                borderTop: "1px solid var(--color-hairline)",
                                backgroundColor: isSelected ? "var(--color-accent-wash)" : "transparent",
                              }}
                            >
                              <td className="px-5 py-3 font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                                {stockOutOrder.order_no}
                              </td>
                              <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
                                {new Date(stockOutOrder.outbound_at).toLocaleString("zh-CN")}
                              </td>
                              <td className="px-4 py-3 text-center font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                                {stockOutOrder.total_quantity}
                              </td>
                              <td className="px-4 py-3 text-right font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                                ¥{formatPrice(stockOutOrder.total_amount)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  )}
                </div>
              </section>
            ) : null}

            <OrderDialogSection title="退货商品明细">
              {!readonly && form.customer_name.trim() && returnableOrdersQuery.isLoading ? (
                <div className="py-16 text-center" style={{ color: "var(--color-ink-faint)" }}>
                  <Loader2 size={16} className="mx-auto animate-spin" />
                </div>
              ) : (
                <div className="min-h-full overflow-x-auto">
                  <table className="order-line-table w-full min-w-[980px] table-fixed text-[13px]">
                    <thead>
                      <tr>
                        <th className="label-caps w-[28%] px-5 py-3 text-left">原销售商品</th>
                        <th className="label-caps w-[34%] px-4 py-3 text-left">可退车架号</th>
                        <th className="label-caps w-[10%] px-4 py-3 text-center">数量</th>
                        <th className="label-caps w-[12%] px-4 py-3 text-center">单价</th>
                        <th className="label-caps w-[16%] px-4 py-3 text-center">小计</th>
                      </tr>
                    </thead>
                    <tbody>
                      {form.items.map((row) => {
                        const quantity = row.selected_frame_numbers.length;
                        const unitPrice = parseMoney(row.unit_price) ?? 0;
                        const lineTotal = quantity > 0 ? quantity * unitPrice : 0;
                        return (
                          <tr
                            key={row.tempId}
                            className="order-line-row"
                            style={{ borderTop: "1px solid var(--color-hairline)" }}
                          >
                            <td className="px-5 py-4 align-top">
                              <div
                                className="order-line-control order-line-control-muted"
                                style={{ color: "var(--color-ink)" }}
                              >
                                {row.from_label || "—"}
                              </div>
                            </td>
                            <td className="px-4 py-4 align-top">
                              <div className="order-frame-list-control">
                                {row.available_frame_numbers.length === 0 ? (
                                  <div className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                                    暂无可退车架号
                                  </div>
                                ) : (
                                  <div className="flex flex-wrap gap-2">
                                    {row.available_frame_numbers.map((frameNumber) => {
                                      const checked = row.selected_frame_numbers.includes(frameNumber);
                                      return readonly ? (
                                        checked ? (
                                          <span key={frameNumber} className="pill pill-accent font-mono tabular-nums">
                                            {frameNumber}
                                          </span>
                                        ) : null
                                      ) : (
                                        <label
                                          key={frameNumber}
                                          className={cn(
                                            "order-frame-choice cursor-pointer",
                                            checked && "order-frame-choice-selected"
                                          )}
                                        >
                                          <input
                                            type="checkbox"
                                            checked={checked}
                                            onChange={() => toggleFrameSelection(row.tempId, frameNumber)}
                                            className="h-3.5 w-3.5"
                                            style={{ accentColor: "var(--color-ink)" }}
                                          />
                                          {frameNumber}
                                        </label>
                                      );
                                    })}
                                  </div>
                                )}
                              </div>
                            </td>
                            <td className="px-4 py-4 align-top">
                              <div
                                className="order-line-control order-line-control-qty order-line-control-muted justify-center font-mono tabular-nums"
                                style={{ color: "var(--color-ink)" }}
                              >
                                {quantity || "—"}
                              </div>
                            </td>
                            <td className="px-4 py-4 align-top">
                              <div
                                className="order-line-control order-line-control-money order-line-control-muted justify-center font-mono tabular-nums"
                                style={{ color: "var(--color-ink)" }}
                              >
                                ¥{row.unit_price || "0.00"}
                              </div>
                            </td>
                            <td className="px-4 py-4 text-center align-top">
                              <div className="order-line-control order-line-control-money order-line-control-muted justify-center font-mono tabular-nums">
                                ¥{formatPrice(lineTotal)}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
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
              <div className="flex flex-wrap items-center gap-5 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
                <span className="flex items-center gap-1.5">
                  <span className="label-caps">车型数</span>
                  <strong className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                    {summary.vehicleTypes}
                  </strong>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="label-caps">总数量</span>
                  <strong className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                    {summary.quantity}
                  </strong>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="label-caps">合计金额</span>
                  <strong className="font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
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
    <CounterpartyQuickCreateDialog
      open={quickCounterpartyOpen}
      role={quickCounterpartyRole}
      initialName={quickCounterpartyInitialName}
      onClose={() => {
        setQuickCounterpartyOpen(false);
        setQuickCounterpartyInitialName("");
      }}
      onCreated={handleCounterpartyCreated}
    />
    </>
  );
}

function compactInputClassName() {
  return "input-ink order-line-control order-line-control-fill px-3";
}
