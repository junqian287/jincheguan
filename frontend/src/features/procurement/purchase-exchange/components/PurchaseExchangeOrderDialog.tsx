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
  fetchPurchaseExchangeProductOptions,
  fetchPurchaseExchangeSourceStockInDetail,
  fetchPurchaseExchangeSourceStockInOrders,
} from "@/features/procurement/purchase-exchange/api/purchase-exchange";
import {
  PURCHASE_EXCHANGE_PRODUCT_OPTIONS_KEY,
  usePurchaseExchangeVehicleOptions,
} from "@/features/procurement/purchase-exchange/hooks/usePurchaseExchangeOrders";
import {
  buildVehicleOptionsFromProducts,
  mergeVehicleOptions,
} from "@/shared/lib/vehicle-option-utils";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { applyCurrentHandlerName } from "@/shared/orders/handlerName";
import { cn, formatPrice } from "@/shared/lib/utils";
import type {
  PurchaseExchangeMeta,
  PurchaseExchangeOrderDetail,
  PurchaseExchangeOrderItemInput,
  PurchaseExchangeProductOption,
  PurchaseExchangeSourceItem,
  PurchaseExchangeVehicleOption,
} from "@/features/procurement/purchase-exchange/types/purchase-exchange";

interface DraftRow {
  tempId: string;
  from_vehicle_id: string;
  from_sku_id: string;
  to_vehicle_id: string;
  to_sku_id: string;
  quantity: string;
  frame_numbers_text: string;
  to_frame_numbers_text: string;
  difference_amount: string;
}

interface FormState {
  exchange_date: string;
  source_stock_in_order_id: string;
  source_stock_in_order_no: string;
  supplier_name: string;
  handler_name: string;
  warehouse_name: string;
  remark: string;
  items: DraftRow[];
}

export interface PurchaseExchangeDialogPayload {
  exchange_at?: string;
  source_stock_in_order_id?: string;
  source_stock_in_order_no?: string;
  supplier_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  remark?: string;
  items: PurchaseExchangeOrderItemInput[];
}

interface PurchaseExchangeOrderDialogProps {
  open: boolean;
  mode: "create" | "edit" | "view";
  order: PurchaseExchangeOrderDetail | null;
  meta: PurchaseExchangeMeta | undefined;
  busy: boolean;
  presentation?: OrderDialogPresentation;
  onReset?: () => void;
  onClose: () => void;
  onSaveDraft: (payload: PurchaseExchangeDialogPayload) => Promise<void>;
  onConfirm: (payload: PurchaseExchangeDialogPayload) => Promise<void>;
  onVoid?: () => Promise<void>;
  onPrint?: () => void;
  onExport?: () => void;
}

const DEFAULT_HANDLER = "";

function makeRow(overrides?: Partial<DraftRow>): DraftRow {
  return {
    tempId: Math.random().toString(36).slice(2, 10),
    from_vehicle_id: "",
    from_sku_id: "",
    to_vehicle_id: "",
    to_sku_id: "",
    quantity: "",
    frame_numbers_text: "",
    to_frame_numbers_text: "",
    difference_amount: "",
    ...overrides,
  };
}

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function toExchangeIso(value: string) {
  const now = new Date();
  const date = new Date(`${value}T00:00:00`);
  date.setHours(now.getHours(), now.getMinutes(), now.getSeconds(), now.getMilliseconds());
  return date.toISOString();
}

function parseQuantity(value: string) {
  const num = Number(value);
  return Number.isInteger(num) && num > 0 ? num : null;
}

function parseMoney(value: string) {
  if (!value.trim()) return 0;
  const num = Number(value);
  return Number.isFinite(num) ? num : 0;
}

function parseFrameNumbers(value: string) {
  return value
    .split(/[\s,，、]+/)
    .map((item) => item.trim().toUpperCase())
    .filter(Boolean);
}

function rowHasContent(row: DraftRow) {
  return Boolean(
    row.from_vehicle_id ||
      row.from_sku_id ||
      row.to_vehicle_id ||
      row.to_sku_id ||
      row.quantity ||
      row.frame_numbers_text.trim() ||
      row.to_frame_numbers_text.trim() ||
      row.difference_amount
  );
}

function mapDefaultForm(meta: PurchaseExchangeMeta | undefined): FormState {
  return {
    exchange_date: todayString(),
    source_stock_in_order_id: "",
    source_stock_in_order_no: "",
    supplier_name: "",
    handler_name: meta?.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(undefined, meta?.warehouses),
    remark: "",
    items: [makeRow()],
  };
}

function mapOrderToForm(order: PurchaseExchangeOrderDetail | null, meta: PurchaseExchangeMeta | undefined): FormState {
  if (!order) return mapDefaultForm(meta);
  return {
    exchange_date: order.exchange_at.slice(0, 10),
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
              from_vehicle_id: item.from_vehicle_id,
              from_sku_id: item.from_sku_id,
              to_vehicle_id: item.to_vehicle_id,
              to_sku_id: item.to_sku_id,
              quantity: String(item.quantity),
              frame_numbers_text: item.frame_numbers.join(","),
              to_frame_numbers_text: item.to_frame_numbers.join(","),
              difference_amount: item.difference_amount,
            })
          )
        : [makeRow()],
  };
}

function productDropdownOptions(options: PurchaseExchangeProductOption[]): DropdownOption[] {
  return options.map((item) => ({
    value: item.sku_id,
    label: item.label,
  }));
}

export function PurchaseExchangeOrderDialog({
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
}: PurchaseExchangeOrderDialogProps) {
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
    Record<string, PurchaseExchangeVehicleOption>
  >({});
  const deferredVehicleQuery = useDeferredValue(vehicleQuery);
  const canCreateSupplier = hasPermission(user, "counterparties.manage");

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
    () =>
      Array.from(
        new Set(
          form.items
            .flatMap((item) => [item.from_vehicle_id, item.to_vehicle_id])
            .filter(Boolean)
        )
      ),
    [form.items]
  );
  const vehicleOptionsQuery = usePurchaseExchangeVehicleOptions(deferredVehicleQuery.trim(), open);
  const sourceStockInOrdersQuery = useQuery({
    queryKey: ["purchaseExchangeSourceStockInOrders", form.supplier_name.trim()],
    queryFn: () =>
      fetchPurchaseExchangeSourceStockInOrders({
        supplier_name: form.supplier_name.trim() || undefined,
        limit: 200,
      }),
    enabled: open && !readonly,
    staleTime: 15_000,
  });
  const sourceStockInDetailQuery = useQuery({
    queryKey: ["purchaseExchangeSourceStockInDetail", form.source_stock_in_order_id],
    queryFn: () => fetchPurchaseExchangeSourceStockInDetail(form.source_stock_in_order_id),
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
      queryKey: [PURCHASE_EXCHANGE_PRODUCT_OPTIONS_KEY, vehicleId],
      queryFn: () => fetchPurchaseExchangeProductOptions(vehicleId),
      enabled: open,
      staleTime: 30_000,
    })),
  });
  const productOptionsByVehicle = useMemo(() => {
    const map: Record<string, PurchaseExchangeProductOption[]> = {};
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
    const map: Record<string, PurchaseExchangeSourceItem[]> = {};
    for (const item of sourceProducts) {
      map[item.vehicle_id] = [...(map[item.vehicle_id] ?? []), item];
    }
    return map;
  }, [sourceProducts]);
  const productLoadingByVehicle = useMemo(() => {
    const map: Record<string, boolean> = {};
    selectedVehicleIds.forEach((vehicleId, index) => {
      map[vehicleId] = Boolean(productOptionQueries[index]?.isLoading);
    });
    return map;
  }, [productOptionQueries, selectedVehicleIds]);
  const products = useMemo(() => Object.values(productOptionsByVehicle).flat(), [productOptionsByVehicle]);
  const allProducts = useMemo(() => {
    if (sourceProducts.length === 0) return products;
    const sourceSkuIds = new Set(sourceProducts.map((item) => item.sku_id));
    return [
      ...sourceProducts,
      ...products.filter((item) => !sourceSkuIds.has(item.sku_id)),
    ];
  }, [products, sourceProducts]);
  const sourceProductMap = useMemo(
    () => Object.fromEntries(sourceProducts.map((item) => [item.sku_id, item])) as Record<string, PurchaseExchangeSourceItem>,
    [sourceProducts]
  );
  const selectedVehicleFallbackOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        allProducts,
        (product): PurchaseExchangeVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.model_name,
          brand: product.brand,
          model_name: product.model_name,
        })
      ),
    [allProducts]
  );
  const sourceVehicleOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        sourceProducts,
        (product): PurchaseExchangeVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.model_name,
          brand: product.brand,
          model_name: product.model_name,
        })
      ),
    [sourceProducts]
  );
  const metaVehicleOptions = useMemo(
    () =>
      buildVehicleOptionsFromProducts(
        meta?.product_options,
        (product): PurchaseExchangeVehicleOption => ({
          vehicle_id: product.vehicle_id,
          label: product.model_name,
          brand: product.brand,
          model_name: product.model_name,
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
        PurchaseExchangeVehicleOption
      >,
    [vehicleOptions]
  );
  const productMap = useMemo(
    () =>
      Object.fromEntries(allProducts.map((item) => [item.sku_id, item])) as Record<string, PurchaseExchangeProductOption>,
    [allProducts]
  );
  const vehicleDropdownOptions: DropdownOption[] = useMemo(
    () =>
      vehicleOptions.map((item) => ({
        value: item.vehicle_id,
        label: item.label,
        searchText: `${item.brand} ${item.model_name}`,
      })),
    [vehicleOptions]
  );
  const sourceVehicleDropdownOptions: DropdownOption[] = useMemo(
    () =>
      sourceVehicleOptions.map((item) => ({
        value: item.vehicle_id,
        label: item.label,
        searchText: `${item.brand} ${item.model_name}`,
      })),
    [sourceVehicleOptions]
  );

  useEffect(() => {
    if (!open) return undefined;

    return setAssistantPageContextOverride({
      resource_type: order?.id ? "purchase_exchange_order" : "purchase_exchange_form",
      resource_id: order?.id ?? null,
      filters: {
        order_id: order?.id ?? null,
        order_no: order?.order_no ?? null,
        supplier_name: form.supplier_name.trim() || null,
        warehouse_name: form.warehouse_name.trim() || null,
        handler_name: form.handler_name.trim() || null,
        remark: form.remark.trim() || null,
        purchase_exchange_form_items: form.items
          .map((row) => {
            const fromProduct = row.from_sku_id ? productMap[row.from_sku_id] ?? null : null;
            const toProduct = row.to_sku_id ? productMap[row.to_sku_id] ?? null : null;
            const fromVehicle = row.from_vehicle_id ? vehicleMap[row.from_vehicle_id] ?? null : null;
            const toVehicle = row.to_vehicle_id ? vehicleMap[row.to_vehicle_id] ?? null : null;
            return {
              from_sku_id: row.from_sku_id || null,
              from_product_query: fromProduct?.model_name ?? fromVehicle?.model_name ?? null,
              from_color: fromProduct?.color ?? null,
	              to_sku_id: row.to_sku_id || null,
	              to_product_query: toProduct?.model_name ?? toVehicle?.model_name ?? null,
	              to_color: toProduct?.color ?? null,
	              quantity: parseQuantity(row.quantity),
	              frame_numbers: parseFrameNumbers(row.frame_numbers_text),
	              to_frame_numbers: parseFrameNumbers(row.to_frame_numbers_text),
	              difference_amount: parseMoney(row.difference_amount),
	            };
          })
          .filter(
            (item) =>
              item.from_sku_id ||
              item.from_product_query ||
              item.to_sku_id ||
              item.to_product_query
          ),
      },
    });
  }, [form, open, order?.id, order?.order_no, productMap, vehicleMap]);

  if (!open) return null;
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

  function handleSelectVehicle(tempId: string, side: "from" | "to", vehicleId: string) {
    updateRow(tempId, (current) => {
      if (side === "from") {
        return {
          ...current,
          from_vehicle_id: vehicleId,
          from_sku_id: "",
        };
      }
      return {
        ...current,
        to_vehicle_id: vehicleId,
        to_sku_id: "",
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

  function buildPayload(options?: { requireFrames?: boolean }): PurchaseExchangeDialogPayload {
    const requireFrames = Boolean(options?.requireFrames);
    const errors: string[] = [];
    const items = form.items.filter(rowHasContent).map((row, index) => {
      if (!row.from_sku_id) errors.push(`第 ${index + 1} 行未选择换出商品`);
      if (!row.to_sku_id) errors.push(`第 ${index + 1} 行未选择换入商品`);
      if (row.from_sku_id && row.to_sku_id && row.from_sku_id === row.to_sku_id) {
        errors.push(`第 ${index + 1} 行换出和换入商品不能相同`);
      }
      const quantity = parseQuantity(row.quantity);
      if (!quantity) errors.push(`第 ${index + 1} 行请填写数量`);
      const frameNumbers = parseFrameNumbers(row.frame_numbers_text);
      const toFrameNumbers = parseFrameNumbers(row.to_frame_numbers_text);
      if (requireFrames && frameNumbers.length === 0) errors.push(`第 ${index + 1} 行请填写换出车架号`);
      if (requireFrames && toFrameNumbers.length === 0) errors.push(`第 ${index + 1} 行请填写换入车架号`);
      if (quantity && frameNumbers.length > 0 && frameNumbers.length !== quantity) {
        errors.push(`第 ${index + 1} 行换出车架号数量必须等于换货数量`);
      }
      if (quantity && toFrameNumbers.length > 0 && toFrameNumbers.length !== quantity) {
        errors.push(`第 ${index + 1} 行换入车架号数量必须等于换货数量`);
      }
      const sourceProduct = row.from_sku_id ? sourceProductMap[row.from_sku_id] : undefined;
      if (hasLoadedSourceDetail && row.from_sku_id && !sourceProduct) {
        errors.push(`第 ${index + 1} 行换出商品不属于来源入库单或已不可换`);
      }
      if (sourceProduct) {
        const allowedFrames = new Set(sourceProduct.available_frame_numbers);
        const invalidFrame = frameNumbers.find((frameNumber) => !allowedFrames.has(frameNumber));
        if (invalidFrame) errors.push(`第 ${index + 1} 行换出车架号不在来源入库单可换范围：${invalidFrame}`);
      }
      return {
        from_sku_id: row.from_sku_id,
        to_sku_id: row.to_sku_id,
        quantity: quantity ?? 0,
        frame_numbers: frameNumbers,
        to_frame_numbers: toFrameNumbers,
        difference_amount: parseMoney(row.difference_amount),
      };
    });

    if (!form.exchange_date) errors.push("请选择换货日期");
    if (!form.source_stock_in_order_id) errors.push("请先选择来源入库单");
    if (!form.supplier_name.trim()) errors.push("请填写供应商");
    if (!form.handler_name.trim()) errors.push("请填写经办人");
    if (items.length === 0) errors.push("请至少添加一条换货明细");
    if (errors.length > 0) throw new Error(errors[0]);

    return {
      exchange_at: toExchangeIso(form.exchange_date),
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
      const payload = buildPayload({ requireFrames: true });
      const outFrames = payload.items.flatMap((item) => item.frame_numbers ?? []);
      const inFrames = payload.items.flatMap((item) => item.to_frame_numbers ?? []);
      const ok = window.confirm(
        [
          "确认采购换货？",
          `来源入库单：${form.source_stock_in_order_no || form.source_stock_in_order_id}`,
          `库存影响：换出减少 ${summary.quantity} 台，换入增加 ${summary.quantity} 台，仓库 ${form.warehouse_name}`,
          `财务影响：补退差额 ¥${formatPrice(summary.amount)}`,
          `换出车架号：${outFrames.join("、")}`,
          `换入车架号：${inFrames.join("、")}`,
        ].join("\n")
      );
      if (!ok) return;
      await onConfirm(payload);
      if (!isPageMode) onClose();
    } catch (error) {
      setValidationError(error instanceof Error ? error.message : "确认换货失败");
    }
  }

  async function handleVoid() {
    if (!order || !onVoid) return;
    const ok = window.confirm(
      [
        `确认作废采购换货单 ${order.order_no}？`,
        "系统会反向恢复换出/换入库存、单车状态，并冲销关联财务记录。",
        "如果换入车已经发生后续流转，后端会拒绝作废。",
      ].join("\n")
    );
    if (!ok) return;
    await onVoid();
  }

  const summary = form.items.reduce(
    (acc, row) => {
      const quantity = parseQuantity(row.quantity) ?? 0;
      const amount = parseMoney(row.difference_amount);
      if (row.from_sku_id && row.to_sku_id && quantity > 0) {
        acc.items += 1;
        acc.quantity += quantity;
        acc.amount += amount;
      }
      return acc;
    },
    { items: 0, quantity: 0, amount: 0 }
  );

  const titleText = mode === "create" ? "新建采购换货单" : mode === "edit" ? "编辑采购换货单" : "采购换货单详情";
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
                {order.status === "已完成" && onVoid ? (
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
                <OrderDialogField label="换货日期">
                  <input type="date" value={form.exchange_date} onChange={(e) => updateForm("exchange_date", e.target.value)} className={compactInputClassName()} disabled={readonly} />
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
              title="换货明细"
            >
              <div className="min-h-full overflow-x-auto">
	                <table className="order-line-table w-full min-w-[1320px] table-fixed text-[13px]">
	                  <thead>
	                    <tr>
	                      <th className="label-caps w-[22%] px-4 py-3 text-left">换出商品</th>
	                      <th className="label-caps w-[22%] px-4 py-3 text-left">换入商品</th>
	                      <th className="label-caps w-[16%] px-4 py-3 text-left">换出车架号</th>
	                      <th className="label-caps w-[16%] px-4 py-3 text-left">换入车架号</th>
	                      <th className="label-caps w-[7%] px-4 py-3 text-center">数量</th>
	                      <th className="label-caps w-[10%] px-4 py-3 text-center">补退差额</th>
	                      <th className="label-caps w-[5%] px-4 py-3 text-center">库存</th>
	                      <th className="label-caps w-[4%] px-4 py-3 text-center">操作</th>
	                    </tr>
	                  </thead>
                  <tbody>
                    {form.items.map((row) => {
                      const fromProduct = productMap[row.from_sku_id];
                      const toProduct = productMap[row.to_sku_id];
                      const fromProducts = hasLoadedSourceDetail
                        ? sourceProductOptionsByVehicle[row.from_vehicle_id] ?? []
                        : productOptionsByVehicle[row.from_vehicle_id] ?? [];
                      const toProducts = productOptionsByVehicle[row.to_vehicle_id] ?? [];
                      const fromProductLoading =
                        (hasLoadedSourceDetail ? sourceStockInDetailQuery.isLoading : productLoadingByVehicle[row.from_vehicle_id]) ?? false;
                      return (
                        <Fragment key={row.tempId}>
                          <tr className="order-line-row" style={{ borderTop: "1px solid var(--color-hairline)" }}>
                            <td className="px-4 py-4 align-top">
                              <div className="space-y-2">
                                <PortalDropdown
                                  value={row.from_vehicle_id}
                                  onChange={(value) => handleSelectVehicle(row.tempId, "from", value)}
                                  options={hasLoadedSourceDetail ? sourceVehicleDropdownOptions : vehicleDropdownOptions}
                                  placeholder="选择换出车型"
                                  className="order-picker-control order-line-control order-line-control-fill"
                                  disabled={
                                    readonly ||
                                    vehicleOptionsQuery.isLoading ||
                                    sourceStockInDetailQuery.isLoading
                                  }
                                  loading={
                                    vehicleOptionsQuery.isLoading ||
                                    vehicleOptionsQuery.isFetching ||
                                    sourceStockInDetailQuery.isLoading
                                  }
                                  onOpenChange={(nextOpen) => {
                                    if (!nextOpen) setVehicleQuery("");
                                  }}
                                  onSearchChange={setVehicleQuery}
                                  picker={{
                                    title: "选择换出车型",
                                    searchPlaceholder: "搜索车型或品牌",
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
                                    ],
                                  }}
                                />
                                <PortalDropdown
                                  value={row.from_sku_id}
                                  onChange={(value) => updateRow(row.tempId, (current) => ({ ...current, from_sku_id: value }))}
                                  options={productDropdownOptions(fromProducts)}
                                  placeholder={
                                    !row.from_vehicle_id
                                      ? "先选择换出车型"
                                      : fromProductLoading
                                        ? "加载换出商品中"
                                        : "选择换出商品"
                                  }
                                  className="order-picker-control order-line-control order-line-control-fill"
                                  disabled={
                                    readonly ||
                                    !row.from_vehicle_id ||
                                    fromProductLoading
                                  }
                                />
                              </div>
                            </td>
                            <td className="px-4 py-4 align-top">
                              <div className="space-y-2">
                                <PortalDropdown
                                  value={row.to_vehicle_id}
                                  onChange={(value) => handleSelectVehicle(row.tempId, "to", value)}
                                  options={vehicleDropdownOptions}
                                  placeholder="选择换入车型"
                                  className="order-picker-control order-line-control order-line-control-fill"
                                  disabled={readonly || vehicleOptionsQuery.isLoading}
                                  loading={vehicleOptionsQuery.isLoading || vehicleOptionsQuery.isFetching}
                                  onOpenChange={(nextOpen) => {
                                    if (!nextOpen) setVehicleQuery("");
                                  }}
                                  onSearchChange={setVehicleQuery}
                                  picker={{
                                    title: "选择换入车型",
                                    searchPlaceholder: "搜索车型或品牌",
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
                                    ],
                                  }}
                                />
                                <PortalDropdown
                                  value={row.to_sku_id}
                                  onChange={(value) => updateRow(row.tempId, (current) => ({ ...current, to_sku_id: value }))}
                                  options={productDropdownOptions(toProducts)}
                                  placeholder={
                                    !row.to_vehicle_id
                                      ? "先选择换入车型"
                                      : (productLoadingByVehicle[row.to_vehicle_id] ?? false)
                                        ? "加载换入商品中"
                                        : "选择换入商品"
                                  }
                                  className="order-picker-control order-line-control order-line-control-fill"
                                  disabled={
                                    readonly ||
                                    !row.to_vehicle_id ||
                                    (productLoadingByVehicle[row.to_vehicle_id] ?? false)
                                  }
                                />
	                              </div>
	                            </td>
	                            <td className="px-4 py-4 align-top">
	                              <input
	                                type="text"
	                                value={row.frame_numbers_text}
	                                onChange={(e) =>
	                                  updateRow(row.tempId, (current) => ({
	                                    ...current,
	                                    frame_numbers_text: e.target.value,
	                                  }))
	                                }
	                                className={cn(inputClassName(), "font-mono text-[12px]")}
	                                readOnly={readonly}
	                                placeholder="换出车架号"
	                              />
	                            </td>
	                            <td className="px-4 py-4 align-top">
	                              <input
	                                type="text"
	                                value={row.to_frame_numbers_text}
	                                onChange={(e) =>
	                                  updateRow(row.tempId, (current) => ({
	                                    ...current,
	                                    to_frame_numbers_text: e.target.value,
	                                  }))
	                                }
	                                className={cn(inputClassName(), "font-mono text-[12px]")}
	                                readOnly={readonly}
	                                placeholder="换入车架号"
	                              />
	                            </td>
	                            <td className="px-4 py-4 align-top">
	                              <input
                                type="text"
                                inputMode="numeric"
                                value={row.quantity}
                                onChange={(e) => updateRow(row.tempId, (current) => ({ ...current, quantity: e.target.value.replace(/\D/g, "") }))}
                                className={cn(inputClassName(), "order-quantity-input order-line-control-qty text-center")}
                                readOnly={readonly}
                                placeholder="台数"
                              />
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
                                  value={row.difference_amount}
                                  onChange={(e) => updateRow(row.tempId, (current) => ({ ...current, difference_amount: e.target.value.replace(/[^\d.-]/g, "") }))}
                                  className={cn(inputClassName(), "order-money-input pl-7 text-center")}
                                  readOnly={readonly}
                                  placeholder="输入差额"
                                />
                              </div>
                            </td>
                            <td
                              className="px-4 py-4 text-center align-top text-[11.5px]"
                              style={{ color: "var(--color-ink-muted)" }}
                            >
                              <div>
                                <span className="label-caps mr-1">换出</span>
                                <span className="font-mono tabular-nums">
                                  {fromProduct ? `${fromProduct.current_stock} 台` : "—"}
                                </span>
                              </div>
                              <div className="mt-1">
                                <span className="label-caps mr-1">换入</span>
                                <span className="font-mono tabular-nums">
                                  {toProduct ? `${toProduct.current_stock} 台` : "—"}
                                </span>
                              </div>
                            </td>
                            <td className="px-4 py-4 text-center align-top">
                              <button
                                type="button"
                                onClick={() => removeRow(row.tempId)}
                                disabled={readonly}
                                className="order-line-remove-button disabled:opacity-40"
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
                                  aria-label="新增一行换货明细"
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
                  明细数
                  <strong className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>
                    {summary.items}
                  </strong>
                </span>
                <span>
                  总数量
                  <strong className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>
                    {summary.quantity}
                  </strong>
                </span>
                <span>
                  补退差额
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
                  <button onClick={() => void handleSaveDraft()} disabled={busy} className="btn-outline disabled:opacity-60">
                    {busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                    保存草稿
                  </button>
                  <button onClick={() => void handleConfirm()} disabled={busy} className="btn-ink disabled:opacity-60">
                    {busy ? <Loader2 size={14} className="animate-spin" /> : null}
                    完成换货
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
