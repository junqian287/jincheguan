"use client";

import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useDeferredValue, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { FileDown, Info, Loader2, Plus, Printer, Save, Search, Trash2, X } from "lucide-react";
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
import {
  fetchStockOutFrameOptions,
  fetchStockOutProductOptions,
} from "@/features/sales/stock-out/api/stock-out";
import {
  STOCK_OUT_FRAME_OPTIONS_KEY,
  STOCK_OUT_PRODUCT_OPTIONS_KEY,
  useStockOutVehicleOptions,
} from "@/features/sales/stock-out/hooks/useStockOutOrders";
import { useStockOutPlateHandlingPreference } from "@/features/sales/stock-out/lib/plateHandlingPreference";
import { CounterpartyQuickCreateDialog } from "@/features/partners";
import { fetchCounterparties, updateCounterparty } from "@/features/partners/api/counterparties";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { safeExternalHref } from "@/shared/lib/safe-url";
import { uploadAttachment } from "@/shared/storage/api/upload";
import { AccountQuickCreateDialog } from "@/features/finance/components/AccountQuickCreateDialog";
import type { Account } from "@/features/finance/types/account";
import {
  SALES_BUSINESS_TYPE_OPTIONS,
  type SalesBusinessType,
} from "@/features/sales/lib/business";
import type { Counterparty, CounterpartyPayload, CounterpartyRole } from "@/features/partners/types/counterparty";
import { buildWarehouseOptions, pickWarehouseName } from "@/features/inventory/warehouses/lib/warehouse-options";
import { applyCurrentHandlerName } from "@/shared/orders/handlerName";
import { formatPrice } from "@/shared/lib/utils";
import type {
  StockOutAccountOption,
  StockOutFrameAfterSales,
  StockOutMeta,
  StockOutOrderDetail,
  StockOutOrderItemInput,
  PlateHandlingType,
  StockOutProductOption,
  StockOutType,
  VehicleUnitOutboundFlags,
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
  frame_after_sales: StockOutFrameAfterSales[];
  /**
   * 行级上牌办理方式：代办会进入验车/上牌流程，自办只记录办理方式。
   */
  plateHandling: PlateHandlingType;
}

interface OwnerProfileDraft {
  /** 当前所绑定的客户 id；未匹配到时为 null */
  customer_id: string | null;
  phone: string;
  address: string;
  id_card_number: string;
  id_card_front_key: string;
  id_card_front_url: string;
  id_card_back_key: string;
  id_card_back_url: string;
}

const EMPTY_OWNER_PROFILE: OwnerProfileDraft = {
  customer_id: null,
  phone: "",
  address: "",
  id_card_number: "",
  id_card_front_key: "",
  id_card_front_url: "",
  id_card_back_key: "",
  id_card_back_url: "",
};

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
  /** 当前出库单客户的"上牌车主资料"草稿；选择代办后可选填并同步。 */
  ownerProfile: OwnerProfileDraft;
}

interface StockOutFormDefaults {
  handlers: string[];
  warehouses: string[];
}

interface StockOutOrderDialogProps {
  open: boolean;
  mode: DialogMode;
  order: StockOutOrderDetail | null;
  meta: StockOutMeta | undefined;
  businessType: SalesBusinessType;
  customerLabel: string;
  busy: boolean;
  presentation?: OrderDialogPresentation;
  onReset?: () => void;
  onBusinessTypeChange?: (businessType: SalesBusinessType) => void;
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
    frame_after_sales: [],
    plateHandling: "self",
    ...overrides,
  };
}

// 客户上牌资料 — 手机号 11 位纯数字;身份证号 18 位(前 17 位数字,末位数字或大写 X)
const PHONE_PATTERN = /^\d{11}$/;
const ID_CARD_PATTERN = /^\d{17}[\dX]$/;

function isMaskedIdCardNumber(value: string) {
  return value.includes("*");
}

function sanitizePhoneInput(raw: string): string {
  return raw.replace(/\D/g, "").slice(0, 11);
}

function sanitizeIdCardInput(raw: string): string {
  const upper = raw.toUpperCase();
  const head = upper.slice(0, 17).replace(/\D/g, "");
  const tail = upper.slice(17, 18).replace(/[^0-9X]/g, "");
  return head + tail;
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
  defaults: StockOutFormDefaults,
  businessType: SalesBusinessType
): FormState {
  if (!order) {
    return {
      outbound_type: businessType,
      outbound_date: todayString(),
      customer_name: "",
      account_id: "",
      handler_name: defaults.handlers[0] ?? DEFAULT_HANDLER,
      warehouse_name: pickWarehouseName(undefined, defaults.warehouses),
      remark: "",
      discount_amount: "",
      received_amount: "",
      items: [makeRow()],
      ownerProfile: { ...EMPTY_OWNER_PROFILE },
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
    handler_name: order.handler_name ?? defaults.handlers[0] ?? DEFAULT_HANDLER,
    warehouse_name: pickWarehouseName(order.warehouse_name, defaults.warehouses),
    remark: order.remark ?? "",
    discount_amount: discountAmount > 0 ? String(discountAmount) : "",
    received_amount: String(receivedAmount),
    items: order.items.length
        ? order.items.map((item) => {
            const inputs = item.vehicle_unit_inputs ?? [];
            return makeRow({
              sku_id: item.sku_id,
              vehicle_id: item.vehicle_id,
              vehicle_label: item.vehicle_name,
              selected_color: item.sku_color ?? "",
              quantity: String(item.quantity),
              unit_price: item.unit_price,
              remark: item.remark ?? "",
              frame_numbers: item.frame_numbers ?? [],
              frame_after_sales: item.frame_after_sales ?? [],
              plateHandling: resolvePlateHandling(inputs),
            });
          })
      : [makeRow()],
    ownerProfile: { ...EMPTY_OWNER_PROFILE },
  };
}

function parseMoney(value: string) {
  if (!value.trim()) return undefined;
  const num = Number(value);
  return Number.isFinite(num) ? num : undefined;
}

function formatMoneyInput(value: number) {
  if (!Number.isFinite(value)) return "";
  return Number(value.toFixed(2)).toString();
}

function hasManualReceivedAmount(order: StockOutOrderDetail | null) {
  if (!order?.received_amount) return false;
  const receivedAmount = Number(order.received_amount);
  const totalAmount = Number(order.total_amount ?? 0);
  if (!Number.isFinite(receivedAmount) || !Number.isFinite(totalAmount)) return true;
  return receivedAmount !== totalAmount;
}

function resolvePlateHandling(inputs: VehicleUnitOutboundFlags[]): PlateHandlingType {
  if (inputs.some((input) => input.plate_handling_type === "self")) {
    return "self";
  }
  if (
    inputs.some(
      (input) =>
        input.plate_handling_type === "agency" ||
        Boolean(input.needs_plate) ||
        Boolean(input.needs_inspection),
    )
  ) {
    return "agency";
  }
  return "none";
}

function parseQuantity(value: string) {
  const num = Number(value);
  return Number.isInteger(num) && num > 0 ? num : null;
}

function requiresFrameNumberTracking(vehicleCategory: string | null | undefined) {
  return vehicleCategory === "三轮车" || vehicleCategory === "两轮车";
}

function describeFrameAfterSales(item: StockOutFrameAfterSales | undefined) {
  if (!item) return "";
  const parts = [`状态：${item.status}`];
  if (item.sales_exchange_order_no) parts.push(`换货单：${item.sales_exchange_order_no}`);
  if (item.replacement_frame_number) parts.push(`换入车架号：${item.replacement_frame_number}`);
  if (item.sales_return_order_no) parts.push(`退货单：${item.sales_return_order_no}`);
  return parts.join("；");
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

function hasOwnerProfileContent(profile: OwnerProfileDraft) {
  return Boolean(
    profile.phone.trim() ||
    profile.address.trim() ||
    profile.id_card_number.trim() ||
    profile.id_card_front_key ||
    profile.id_card_front_url ||
    profile.id_card_back_key ||
    profile.id_card_back_url
  );
}

export function StockOutOrderDialog({
  open,
  mode,
  order,
  meta,
  businessType,
  customerLabel,
  busy,
  presentation = "dialog",
  onReset,
  onBusinessTypeChange,
  onClose,
  onSaveDraft,
  onConfirm,
  onPrint,
  onExport,
}: StockOutOrderDialogProps) {
  const isPageMode = presentation === "page";
  const handleReset = onReset ?? onClose;
  const formDefaultHandlersKey = JSON.stringify(meta?.handlers ?? []);
  const formDefaultWarehousesKey = JSON.stringify(meta?.warehouses ?? []);
  const formDefaults = useMemo<StockOutFormDefaults>(
    () => ({
      handlers: JSON.parse(formDefaultHandlersKey) as string[],
      warehouses: JSON.parse(formDefaultWarehousesKey) as string[],
    }),
    [formDefaultHandlersKey, formDefaultWarehousesKey]
  );
  const { user } = useAuth();
  const [plateHandlingEnabled] = useStockOutPlateHandlingPreference(user);
  const queryClient = useQueryClient();
  const canCreateCounterparty = hasPermission(user, "counterparties.manage");
  const canSyncCounterparty = hasPermission(user, "counterparties.manage");
  const quickCounterpartyRole: CounterpartyRole = businessType === "批发" ? "经销商" : "客户";
  const currentHandlerName = user?.real_name?.trim() || formDefaults.handlers[0] || DEFAULT_HANDLER;
  const readOnly = mode === "view";
  const lineColumnCount = plateHandlingEnabled ? 8 : 7;
  const currentHandlerNameRef = useRef(currentHandlerName);
  const [form, setForm] = useState<FormState>(() =>
    applyCurrentHandlerName(mapOrderToForm(order, formDefaults, businessType), currentHandlerName, readOnly)
  );
  const [initialFingerprint, setInitialFingerprint] = useState(() =>
    getFingerprint(
      applyCurrentHandlerName(mapOrderToForm(order, formDefaults, businessType), currentHandlerName, readOnly)
    )
  );
  const [receivedAmountTouched, setReceivedAmountTouched] = useState(() =>
    hasManualReceivedAmount(order)
  );
  const [validationError, setValidationError] = useState<string | null>(null);
  const [vehiclePickerRowId, setVehiclePickerRowId] = useState<string | null>(null);
  const [framePickerRowId, setFramePickerRowId] = useState<string | null>(null);
  const [quickCustomerOpen, setQuickCustomerOpen] = useState(false);
  const [quickCounterpartyInitialName, setQuickCounterpartyInitialName] = useState("");
  const [selectedCounterparty, setSelectedCounterparty] = useState<Counterparty | null>(null);
  const [counterpartyDetail, setCounterpartyDetail] = useState<Counterparty | null>(null);
  const [quickAccountOpen, setQuickAccountOpen] = useState(false);
  const [quickAccountInitialName, setQuickAccountInitialName] = useState("");
  const [createdAccounts, setCreatedAccounts] = useState<StockOutAccountOption[]>([]);
  const [vehicleSearch, setVehicleSearch] = useState("");
  const [frameSearch, setFrameSearch] = useState("");
  const [ownerUploadError, setOwnerUploadError] = useState<string | null>(null);
  const [ownerProfileOpen, setOwnerProfileOpen] = useState(false);
  const deferredVehicleSearch = useDeferredValue(vehicleSearch);
  const deferredFrameSearch = useDeferredValue(frameSearch);
  const selectedCustomerName = form.customer_name.trim();
  const hasSelectedCustomer = Boolean(selectedCustomerName && selectedCustomerName !== "全部");
  const requireCustomerFirst = !readOnly && !hasSelectedCustomer;
  const customerFirstMessage = `请先选择${customerLabel}`;

  useEffect(() => {
    currentHandlerNameRef.current = currentHandlerName;
  }, [currentHandlerName]);

  useEffect(() => {
    if (!open) return;
    const next = applyCurrentHandlerName(
      mapOrderToForm(order, formDefaults, businessType),
      currentHandlerNameRef.current,
      readOnly
    );
    setForm(next);
    setInitialFingerprint(getFingerprint(next));
    setReceivedAmountTouched(hasManualReceivedAmount(order));
    setValidationError(null);
    setVehiclePickerRowId(null);
    setFramePickerRowId(null);
    setQuickCustomerOpen(false);
    setQuickCounterpartyInitialName("");
    setSelectedCounterparty(null);
    setCounterpartyDetail(null);
    setQuickAccountOpen(false);
    setQuickAccountInitialName("");
    setVehicleSearch("");
    setFrameSearch("");
    setOwnerUploadError(null);
    setOwnerProfileOpen(false);
  }, [businessType, formDefaults, open, order, readOnly]);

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
      enabled: open && Boolean(vehicleId),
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
  const agencyPlateRows = useMemo(
    () =>
      form.items.filter((row) => {
        if (!plateHandlingEnabled || row.plateHandling !== "agency") return false;
        const product = row.sku_id ? productMap[row.sku_id] : undefined;
        return requiresFrameNumberTracking(product?.vehicle_category) || row.frame_numbers.length > 0;
      }),
    [form.items, plateHandlingEnabled, productMap]
  );
  const agencyFrameNumbers = useMemo(
    () => Array.from(new Set(agencyPlateRows.flatMap((row) => row.frame_numbers))),
    [agencyPlateRows]
  );
  const ownerProfileHasContent = hasOwnerProfileContent(form.ownerProfile);
  useEffect(() => {
    if (agencyPlateRows.length === 0) setOwnerProfileOpen(false);
  }, [agencyPlateRows.length]);
  const selectedSkuIds = useMemo(
    () => Array.from(new Set(form.items.map((item) => item.sku_id).filter(Boolean))),
    [form.items]
  );
  const selectedWarehouseName = form.warehouse_name.trim();
  const frameOptionQueries = useQueries({
    queries: selectedSkuIds.map((skuId) => ({
      queryKey: [STOCK_OUT_FRAME_OPTIONS_KEY, skuId, selectedWarehouseName],
      queryFn: () => fetchStockOutFrameOptions(skuId, selectedWarehouseName),
      enabled: open && !readOnly && Boolean(selectedWarehouseName),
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

  // 拉取当前所选客户的已有资料（手机/地址/身份证），用于回填订单级车主资料抽屉。
  const customerNameForLookup = form.customer_name.trim();
  const counterpartyLookupQuery = useQuery({
    queryKey: ["counterparty-by-name-for-stockout", quickCounterpartyRole, customerNameForLookup],
    queryFn: () =>
      fetchCounterparties({
        role: quickCounterpartyRole,
        status: "启用",
        search: customerNameForLookup,
        limit: 20,
      }),
    enabled: open && Boolean(customerNameForLookup),
    staleTime: 30_000,
  });
  const matchedCustomer = useMemo(() => {
    if (!customerNameForLookup) return null;
    const items = counterpartyLookupQuery.data?.items ?? [];
    return (
      items.find((row) => row.name.trim() === customerNameForLookup) ?? null
    );
  }, [counterpartyLookupQuery.data, customerNameForLookup]);
  const selectedCounterpartyForCustomer = useMemo(
    () =>
      selectedCounterparty?.name.trim() === customerNameForLookup
        ? selectedCounterparty
        : matchedCustomer,
    [customerNameForLookup, matchedCustomer, selectedCounterparty]
  );

  // 客户切换后，把已有的 phone/address/idcard 填进 ownerProfile（仅当切换到不同客户时覆盖）
  useEffect(() => {
    if (!open) return;
    setForm((prev) => {
      const targetId = selectedCounterpartyForCustomer?.id ?? null;
      if (prev.ownerProfile.customer_id === targetId) return prev;
      const nextProfile: OwnerProfileDraft = selectedCounterpartyForCustomer
        ? {
            customer_id: selectedCounterpartyForCustomer.id,
            phone: selectedCounterpartyForCustomer.phone ?? "",
            address: selectedCounterpartyForCustomer.address ?? "",
            id_card_number: selectedCounterpartyForCustomer.id_card_number ?? "",
            id_card_front_key: selectedCounterpartyForCustomer.id_card_front_key ?? "",
            id_card_front_url: selectedCounterpartyForCustomer.id_card_front_url ?? "",
            id_card_back_key: selectedCounterpartyForCustomer.id_card_back_key ?? "",
            id_card_back_url: selectedCounterpartyForCustomer.id_card_back_url ?? "",
          }
        : { ...EMPTY_OWNER_PROFILE };
      return { ...prev, ownerProfile: nextProfile };
    });
  }, [selectedCounterpartyForCustomer, open]);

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

  useEffect(() => {
    if (!open) return undefined;

    return setAssistantPageContextOverride({
      resource_type: order?.id ? "stock_out_order" : "stock_out_form",
      resource_id: order?.id ?? null,
      filters: {
        order_id: order?.id ?? null,
        order_no: order?.order_no ?? null,
        outbound_type: form.outbound_type,
        customer_name: form.customer_name.trim() || null,
        warehouse_name: form.warehouse_name.trim() || null,
        handler_name: form.handler_name.trim() || null,
        remark: form.remark.trim() || null,
        stock_out_form_items: form.items
          .map((row) => {
            const product = row.sku_id ? productMap[row.sku_id] ?? null : null;
            const quantity = getRowQuantity(row, product);
            return {
              sku_id: row.sku_id || null,
              product_query: product?.model_name ?? (row.vehicle_label.trim() || null),
              color: row.selected_color || product?.color || null,
              quantity: quantity > 0 ? quantity : null,
              unit_price: parseMoney(row.unit_price) ?? null,
              frame_numbers: row.frame_numbers,
              remark: row.remark.trim() || null,
            };
          })
          .filter((item) => item.sku_id || item.product_query || item.frame_numbers.length > 0),
      },
    });
  }, [form, open, order?.id, order?.order_no, productMap]);

  if (!open) return null;

  const createdAccountIds = new Set(createdAccounts.map((item) => item.id));
  const accounts = [
    ...createdAccounts,
    ...(meta?.accounts ?? []).filter((item) => !createdAccountIds.has(item.id)),
  ];
  const accountOptions = accounts.map((item) => ({
    value: item.id,
    label: `${item.name} · ${item.account_type}`,
    searchText: `${item.name} ${item.account_type} ${item.balance}`,
  }));
  const accountMap = Object.fromEntries(accounts.map((item) => [item.id, item]));
  const warehouseOptions = buildWarehouseOptions(meta?.warehouses, form.warehouse_name);
  const dirty = getFingerprint(form) !== initialFingerprint;
  const originalAmount = form.items.reduce((sum, row) => {
    const unitPrice = Number(row.unit_price);
    if (!Number.isFinite(unitPrice)) return sum;
    return sum + getRowQuantity(row, row.sku_id ? productMap[row.sku_id] ?? null : null) * unitPrice;
  }, 0);
  const discountAmount = parseMoney(form.discount_amount) ?? 0;
  const payableAmount = Math.max(originalAmount - discountAmount, 0);
  const autoReceivedAmountInput = payableAmount > 0 ? formatMoneyInput(payableAmount) : "";
  const receivedAmountInputValue = readOnly
    ? formatMoneyInput(parseMoney(form.received_amount) ?? payableAmount)
    : receivedAmountTouched
      ? form.received_amount
      : autoReceivedAmountInput;
  const receivedAmount = parseMoney(receivedAmountInputValue) ?? payableAmount;

  function updateForm<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleReceivedAmountChange(value: string) {
    setReceivedAmountTouched(true);
    updateForm("received_amount", value);
  }

  function handleBusinessTypeSelect(value: string) {
    const nextBusinessType: SalesBusinessType = value === "批发" ? "批发" : "零售";
    if (nextBusinessType === businessType) return;
    updateForm("outbound_type", nextBusinessType);
    onBusinessTypeChange?.(nextBusinessType);
  }

  function handleOpenQuickAccount(searchInput: string) {
    setQuickAccountInitialName(searchInput);
    setQuickAccountOpen(true);
  }

  function handleOpenQuickCounterparty(searchInput: string) {
    setQuickCounterpartyInitialName(searchInput);
    setQuickCustomerOpen(true);
  }

  function handleOpenVehiclePicker(tempId: string) {
    setVehiclePickerRowId(tempId);
    setVehicleSearch("");
  }

  function handleOpenFramePicker(tempId: string) {
    setFramePickerRowId(tempId);
    setFrameSearch("");
  }

  function handleCustomerInputChange(value: string) {
    setSelectedCounterparty(null);
    updateForm("customer_name", value);
    if (value.trim()) {
      setValidationError(null);
    }
  }

  function handleCounterpartySelect(counterparty: Counterparty) {
    setSelectedCounterparty(counterparty);
    updateForm("customer_name", counterparty.name);
    setCounterpartyDetail(null);
    setValidationError(null);
  }

  function handleCounterpartyCreated(counterpartyName: string, counterparty?: Counterparty) {
    setSelectedCounterparty(counterparty ?? null);
    setForm((prev) => ({ ...prev, customer_name: counterpartyName }));
    setValidationError(null);
  }

  function handleAccountCreated(account: Account) {
    const option: StockOutAccountOption = {
      id: account.id,
      name: account.name,
      account_type: account.account_type,
      balance: account.balance,
    };
    setCreatedAccounts((prev) =>
      prev.some((item) => item.id === option.id) ? prev : [option, ...prev]
    );
    setForm((prev) => ({ ...prev, account_id: account.id }));
  }

  function updateRow(tempId: string, updater: (row: DraftRow) => DraftRow) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) => (row.tempId === tempId ? updater(row) : row)),
    }));
  }

  function insertRowAfter(tempId: string) {
    setForm((prev) => {
      const index = prev.items.findIndex((row) => row.tempId === tempId);
      const nextItems = [...prev.items];
      nextItems.splice(index >= 0 ? index + 1 : nextItems.length, 0, makeRow());
      return { ...prev, items: nextItems };
    });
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
        items: prev.items.map((row) => {
          if (row.tempId !== tempId) return row;
          const newFrames = checked
            ? row.frame_numbers.includes(frameNumber)
              ? row.frame_numbers
              : [...row.frame_numbers, frameNumber]
            : row.frame_numbers.filter((item) => item !== frameNumber);
          return {
            ...row,
            frame_numbers: newFrames,
          };
        }),
      };
    });
  }

  function setRowNeedsPlate(tempId: string, checked: boolean) {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((row) =>
        row.tempId === tempId
          ? { ...row, plateHandling: checked ? "agency" : "self" }
          : row,
      ),
    }));
  }

  function updateOwnerProfile<K extends keyof OwnerProfileDraft>(
    key: K,
    value: OwnerProfileDraft[K],
  ) {
    setForm((prev) => ({
      ...prev,
      ownerProfile: { ...prev.ownerProfile, [key]: value },
    }));
  }

  async function handleOwnerIdCardUpload(side: "front" | "back", file: File) {
    setOwnerUploadError(null);
    try {
      const result = await uploadAttachment(file, "counterparty_attachment");
      if (side === "front") {
        setForm((prev) => ({
          ...prev,
          ownerProfile: {
            ...prev.ownerProfile,
            id_card_front_key: result.object_key,
            id_card_front_url: result.access_url,
          },
        }));
      } else {
        setForm((prev) => ({
          ...prev,
          ownerProfile: {
            ...prev.ownerProfile,
            id_card_back_key: result.object_key,
            id_card_back_url: result.access_url,
          },
        }));
      }
    } catch (err) {
      setOwnerUploadError(err instanceof Error ? err.message : "上传失败");
    }
  }

  async function handleSubmit(kind: "draft" | "confirm") {
    if (!form.customer_name.trim()) {
      setValidationError(customerFirstMessage);
      return;
    }

    const discountValue = parseMoney(form.discount_amount);
    if (form.discount_amount.trim() && (discountValue === undefined || discountValue < 0)) {
      setValidationError("优惠金额格式不正确");
      return;
    }
    if (discountAmount > originalAmount) {
      setValidationError("优惠金额不能大于车型售价合计");
      return;
    }
    if (receivedAmountTouched && !form.received_amount.trim()) {
      setValidationError("实付金额不能为空");
      return;
    }
    const receivedValue = parseMoney(receivedAmountInputValue);
    if (receivedAmountInputValue.trim() && (receivedValue === undefined || receivedValue < 0)) {
      setValidationError("实付金额格式不正确");
      return;
    }
    if (receivedAmount > payableAmount) {
      setValidationError("实付金额不能大于应付金额");
      return;
    }

    const items: StockOutOrderItemInput[] = [];
    let anyAgencyPlateRow = false;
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
      const agencyFlag = plateHandlingEnabled && requiresFrameTracking && row.plateHandling === "agency";
      const selfHandledFlag = plateHandlingEnabled && requiresFrameTracking && !agencyFlag;
      if (agencyFlag) anyAgencyPlateRow = true;
      items.push({
        sku_id: row.sku_id,
        quantity,
        unit_price: parseMoney(row.unit_price),
        frame_numbers: requiresFrameTracking ? row.frame_numbers : [],
        vehicle_unit_inputs: requiresFrameTracking
          ? row.frame_numbers.map(() => ({
              needs_plate: agencyFlag,
              needs_inspection: agencyFlag,
              plate_handling_type: agencyFlag ? "agency" : selfHandledFlag ? "self" : "none",
            }))
          : [],
        remark: row.remark.trim() || undefined,
      });
    }

    if (items.length === 0) {
      setValidationError("至少需要一条出库明细");
      return;
    }

    if (kind === "confirm" && receivedAmount > 0 && !form.account_id) {
      setValidationError("确认出库前必须选择收款账户");
      return;
    }

    // 有上牌办理方式时，车主资料可选；填写了有效资料才同步回 Counterparty。
    if (anyAgencyPlateRow && selectedCounterpartyForCustomer) {
      const profile = form.ownerProfile;
      const idCardInput = profile.id_card_number.trim().toUpperCase();
      const trimmedPhone = profile.phone.trim();
      const idCardIsMasked = isMaskedIdCardNumber(idCardInput);
      try {
        const counterpartyPayload: Partial<CounterpartyPayload> = {};
        if (PHONE_PATTERN.test(trimmedPhone)) counterpartyPayload.phone = trimmedPhone;
        if (profile.address.trim()) counterpartyPayload.address = profile.address.trim();
        if (idCardInput && !idCardIsMasked && ID_CARD_PATTERN.test(idCardInput)) {
          counterpartyPayload.id_card_number = idCardInput;
        }
        if (profile.id_card_front_key) counterpartyPayload.id_card_front_key = profile.id_card_front_key;
        if (profile.id_card_front_url) counterpartyPayload.id_card_front_url = profile.id_card_front_url;
        if (profile.id_card_back_key) counterpartyPayload.id_card_back_key = profile.id_card_back_key;
        if (profile.id_card_back_url) counterpartyPayload.id_card_back_url = profile.id_card_back_url;

        if (Object.keys(counterpartyPayload).length > 0) {
          if (!canSyncCounterparty) {
            setValidationError("当前账号没有同步客户上牌资料的权限,请联系管理员");
            return;
          }
          await updateCounterparty(selectedCounterpartyForCustomer.id, counterpartyPayload);
          await queryClient.invalidateQueries({ queryKey: ["counterparties"] });
          await queryClient.invalidateQueries({
            queryKey: ["counterparty-by-name-for-stockout"],
          });
        }
      } catch (error) {
        setValidationError(
          error instanceof Error ? error.message : "同步客户上牌资料失败",
        );
        return;
      }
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

  const titleText = mode === "create" ? "新建出库单" : mode === "edit" ? "编辑出库单" : "查看出库单";
  const resetLabel = readOnly ? "关闭" : isPageMode ? (mode === "edit" ? "放弃填写" : "清空") : "取消";

  return (
    <>
    <OrderDialogShell presentation={presentation}>
        <OrderDialogHeader
          title={titleText}
          onClose={onClose}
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
          <OrderDialogInfoSection>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-[140px_150px_240px_220px_180px_220px] md:items-end">
            <OrderDialogField label="业务类型">
              {readOnly || !onBusinessTypeChange ? (
                <div
                  className="order-line-control order-line-control-muted"
                  style={{
                    borderRadius: "var(--radius-md)",
                    border: "1px solid var(--color-hairline)",
                    backgroundColor: "var(--color-surface-muted)",
                    color: "var(--color-ink)",
                  }}
                >
                  {businessType === "批发" ? "批发" : "销售"}
                </div>
              ) : (
                <PortalDropdown
                  value={businessType}
                  onChange={handleBusinessTypeSelect}
                  options={SALES_BUSINESS_TYPE_OPTIONS}
                  disabled={readOnly}
                  className="order-line-control order-line-control-fill"
                  placeholder="选择业务类型"
                />
              )}
            </OrderDialogField>
            <OrderDialogField label="出库日期">
              <input
                type="date"
                value={form.outbound_date}
                onChange={(e) => updateForm("outbound_date", e.target.value)}
                disabled={readOnly}
                className="input-ink order-line-control order-line-control-fill"
              />
            </OrderDialogField>
            <OrderDialogField label={customerLabel}>
              <CounterpartySearchInput
                value={form.customer_name}
                onChange={handleCustomerInputChange}
                onSelect={handleCounterpartySelect}
                onCreate={handleOpenQuickCounterparty}
                onOpenDetail={setCounterpartyDetail}
                selectedCounterparty={selectedCounterpartyForCustomer}
                role={quickCounterpartyRole}
                label={customerLabel}
                canCreate={canCreateCounterparty}
                disabled={readOnly}
                className="order-line-control order-line-control-fill"
                placeholder={`搜索${customerLabel}`}
              />
            </OrderDialogField>
            <OrderDialogField label="收款账户">
              <PortalDropdown
                value={form.account_id}
                onChange={(value) => updateForm("account_id", value)}
                options={accountOptions}
                disabled={readOnly || requireCustomerFirst}
                className="order-line-control order-line-control-fill"
                placeholder={requireCustomerFirst ? customerFirstMessage : "选择收款账户"}
                picker={{
                  title: "选择收款账户",
                  searchPlaceholder: "搜索账户名称或账户类型",
                  action: !readOnly
                    ? {
                      label: "新增收款账户",
                      onClick: ({ searchInput }) => handleOpenQuickAccount(searchInput),
                    }
                    : undefined,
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
            </OrderDialogField>
            <OrderDialogField label="经办人">
              <input
                value={form.handler_name}
                readOnly
                disabled
                className="input-ink order-line-control order-line-control-fill"
              />
            </OrderDialogField>
            <OrderDialogField label="仓库">
              <PortalDropdown
                value={form.warehouse_name}
                onChange={(value) => updateForm("warehouse_name", value)}
                options={warehouseOptions}
                disabled={readOnly || requireCustomerFirst}
                className="order-line-control order-line-control-fill"
                placeholder={requireCustomerFirst ? customerFirstMessage : "选择仓库"}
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

          <OrderDialogSection title="出库明细">
            <div className="min-h-full overflow-x-auto">
              <table className="order-line-table w-full min-w-[1280px] table-fixed text-[13px]">
                <colgroup>
                  <col className="w-[15%]" />
                  <col className="w-[12%]" />
                  <col className="w-[22%]" />
                  <col className="w-[9%]" />
                  <col className="w-[9%]" />
                  <col className="w-[16%]" />
                  <col className="w-[12%]" />
                  <col className="w-[5%]" />
                </colgroup>
                <thead>
                  <tr>
                    <th className="label-caps px-4 py-3 text-left">商品</th>
                    <th className="label-caps px-4 py-3 text-left">颜色</th>
                    <th className="label-caps px-4 py-3 text-left">车架号</th>
                    <th className="label-caps px-4 py-3 text-left">出库数量</th>
                    <th className="label-caps px-4 py-3 text-left">单价</th>
                    <th className="label-caps px-4 py-3 text-left">备注</th>
                    {plateHandlingEnabled ? (
                      <th className="label-caps px-4 py-3 text-center">上牌</th>
                    ) : null}
                    <th className="label-caps px-4 py-3 text-right">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {form.items.map((row) => {
                    const product = row.sku_id ? productMap[row.sku_id] : undefined;
                    const requiresFrameTracking =
                      requiresFrameNumberTracking(product?.vehicle_category) ||
                      row.frame_numbers.length > 0;
                    const rowQuantity = getRowQuantity(row, product ?? null);
                    const productOptionQuery = productOptionQueries[
                      selectedVehicleIds.indexOf(row.vehicle_id)
                    ];
                    const availableSkuOptions = (productOptionsByVehicle[row.vehicle_id] ?? []).filter(
                      (item) => item.available !== false
                    );
                    const colorOptions = availableSkuOptions.filter((item) => item.color);
                    const noColorSku = availableSkuOptions.find((item) => !item.color);
                    const rowColor = row.selected_color || "无颜色区分";
                    return (
                      <Fragment key={row.tempId}>
                        <tr
                          className="order-line-row align-middle transition-colors"
                          style={{ borderTop: "1px solid var(--color-hairline)" }}
                        >
                          <td className="px-4 py-4">
                            <button
                              type="button"
                              onClick={() => handleOpenVehiclePicker(row.tempId)}
                              disabled={readOnly}
                              className="order-picker-control input-ink order-line-control order-line-control-fill justify-between text-left disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              <span style={{ color: row.vehicle_id ? "var(--color-ink)" : "var(--color-ink-faint)" }}>
                                {row.vehicle_label || "选择出库商品"}
                              </span>
                            </button>
                          </td>
                          <td className="px-4 py-4">
                            {readOnly ? (
                              <div
                                className="order-line-control order-line-control-color order-line-control-muted"
                                style={{
                                  color: "var(--color-ink)",
                                }}
                              >
                                {rowColor}
                              </div>
                            ) : !row.vehicle_id ? (
                              <div
                                className="order-line-control order-line-control-color order-line-control-box"
                                style={{ color: "var(--color-ink-faint)" }}
                              >
                                先选择商品
                              </div>
                            ) : productOptionQuery?.isLoading ? (
                              <div
                                className="order-line-control order-line-control-color order-line-control-box"
                                style={{ color: "var(--color-ink-faint)" }}
                              >
                                颜色加载中…
                              </div>
                            ) : productOptionQuery?.isError ? (
                              <button
                                type="button"
                                onClick={() => void productOptionQuery.refetch()}
                                className="order-line-control order-line-control-color order-line-control-box text-left"
                                style={{ color: "var(--color-danger)" }}
                              >
                                颜色加载失败，点击重试
                              </button>
                            ) : colorOptions.length > 0 ? (
                              <PortalDropdown
                                value={row.selected_color}
                                onChange={(value) => handleSelectColor(row.tempId, value)}
                                options={colorOptions.map((item) => ({
                                  value: item.color ?? "",
                                  label: item.color ?? "",
                                }))}
                                placeholder="选择颜色"
                                disabled={readOnly || !row.vehicle_id}
                                className="order-picker-control order-line-control order-line-control-color"
                              />
                            ) : noColorSku ? (
                              <div
                                className="order-line-control order-line-control-color order-line-control-box"
                                style={{ color: "var(--color-ink-faint)" }}
                              >
                                无颜色区分
                              </div>
                            ) : (
                              <div
                                className="order-line-control order-line-control-color order-line-control-box"
                                style={{
                                  color: "var(--color-ink-faint)",
                                }}
                              >
                                暂无可出库库存
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-4">
                            {readOnly ? (
                              <div
                                className="order-line-control order-line-control-frame order-line-control-muted flex-wrap gap-1.5 overflow-hidden text-left"
                                style={{
                                  alignItems: row.frame_numbers.length > 0 ? "center" : undefined,
                                }}
                              >
                                {row.frame_numbers.length > 0 ? (
                                  row.frame_numbers.map((frameNumber) => {
                                    const afterSales = row.frame_after_sales.find(
                                      (item) => item.frame_number === frameNumber
                                    );
                                    return (
                                      <span
                                        key={frameNumber}
                                        className="inline-flex items-center gap-1"
                                        title={describeFrameAfterSales(afterSales)}
                                      >
                                        <span className="pill pill-accent font-mono tabular-nums">
                                          {frameNumber}
                                        </span>
                                        {afterSales ? (
                                          <span className="pill text-[11px]">
                                            {afterSales.status}
                                          </span>
                                        ) : null}
                                      </span>
                                    );
                                  })
                                ) : !requiresFrameTracking ? (
                                  <span className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>无需车架号</span>
                                ) : (
                                  <span className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>无车架号</span>
                                )}
                              </div>
                            ) : requiresFrameTracking && product && (frameNumbersBySku[row.sku_id] ?? []).length > 0 ? (
                              <button
                                type="button"
                                onClick={() => handleOpenFramePicker(row.tempId)}
                                disabled={readOnly}
                                className="order-picker-control order-line-control order-line-control-frame order-line-control-box justify-between text-left transition-colors disabled:cursor-not-allowed"
                                style={{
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
                                      选择车架号
                                    </span>
                                  )}
                                </div>
                              </button>
                            ) : !requiresFrameTracking && row.sku_id ? (
                            <div
                              className="order-line-control order-line-control-frame order-line-control-dashed text-[11.5px]"
                              style={{
                                color: "var(--color-ink-faint)",
                              }}
                              >
                                无需车架号
                              </div>
                            ) : (
                            <div
                              className="order-line-control order-line-control-frame order-line-control-dashed text-[11.5px]"
                              style={{
                                color: "var(--color-ink-faint)",
                              }}
                              >
                                {row.sku_id ? "暂无可选车架号" : "先选择商品"}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-4">
                            {readOnly || requiresFrameTracking ? (
                              <div
                                className="order-line-control order-line-control-qty order-line-control-box justify-center font-mono tabular-nums"
                                style={{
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
                                disabled={readOnly}
                                className="input-ink order-quantity-input order-line-control order-line-control-qty text-center"
                                placeholder="台数"
                              />
                            )}
                          </td>
                          <td className="px-4 py-4">
                            <div
                              className="order-line-control order-line-control-money order-line-control-muted justify-center font-mono tabular-nums"
                              style={{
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
                              className="input-ink order-line-control order-line-control-fill order-remark-input"
                              placeholder="填写备注，可选"
                            />
                          </td>
                          {plateHandlingEnabled ? (
                            <td className="px-4 py-4 text-center">
                              {requiresFrameTracking ? (
                                <label
                                  className={`inline-flex min-h-9 min-w-9 items-center justify-center rounded-md ${
                                    readOnly ? "cursor-default" : "cursor-pointer"
                                  }`}
                                  title={row.plateHandling === "agency" ? "需要上牌" : "不需要上牌"}
                                >
                                  <input
                                    type="checkbox"
                                    checked={row.plateHandling === "agency"}
                                    onChange={(e) => setRowNeedsPlate(row.tempId, e.target.checked)}
                                    disabled={readOnly}
                                    aria-label={`${row.vehicle_label || "商品"}上牌`}
                                    className="h-4 w-4"
                                    style={{ accentColor: "var(--color-ink)" }}
                                  />
                                </label>
                              ) : (
                                <span className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                                  —
                                </span>
                              )}
                            </td>
                          ) : null}
                          <td className="px-4 py-4 text-right">
                            {!readOnly ? (
                              <button
                                type="button"
                                onClick={() =>
                                  setForm((prev) => ({
                                    ...prev,
                                    items: prev.items.length === 1
                                      ? [makeRow()]
                                    : prev.items.filter((item) => item.tempId !== row.tempId),
                                  }))
                                }
                                disabled={readOnly}
                                className="order-line-remove-button disabled:cursor-not-allowed disabled:opacity-40"
                              >
                                <Trash2 size={15} />
                              </button>
                            ) : null}
                          </td>
                        </tr>
                        {!readOnly && row.tempId === form.items[form.items.length - 1]?.tempId ? (
                          <tr>
                            <td colSpan={lineColumnCount} className="px-4 pb-3 pt-0 text-center">
                              <button
                                type="button"
                                onClick={() => insertRowAfter(row.tempId)}
                                disabled={readOnly}
                                className="order-line-add-button disabled:cursor-not-allowed disabled:opacity-40"
                                aria-label="新增一行出库明细"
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
            {plateHandlingEnabled && agencyPlateRows.length > 0 ? (
              <div
                className="mx-4 mb-4 mt-3 flex flex-wrap items-center justify-between gap-3 rounded-lg px-4 py-3 text-[12.5px]"
                style={{
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                }}
              >
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span style={{ color: "var(--color-ink)" }}>
                    已选择上牌{" "}
                    <strong className="font-mono tabular-nums">
                      {agencyFrameNumbers.length > 0
                        ? `${agencyFrameNumbers.length} 台`
                        : `${agencyPlateRows.length} 项`}
                    </strong>
                  </span>
                  <span style={{ color: "var(--color-ink-muted)" }}>
                    车主资料：{ownerProfileHasContent ? "已填写" : "未填写"}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setOwnerProfileOpen(true)}
                  className="btn-outline"
                >
                  {readOnly ? "查看车主资料" : "填写车主资料"}
                </button>
              </div>
            ) : null}
          </OrderDialogSection>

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
        </OrderDialogBody>

        <OrderDialogFooter>
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <OrderDialogSummary className="w-fit max-w-full">
              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 tabular-nums">
                <span>
                  应付金额
                  <strong className="ml-1 font-mono" style={{ color: "var(--color-ink)" }}>
                    ¥{formatPrice(payableAmount)}
                  </strong>
                </span>
                <label className="inline-flex items-center gap-1.5">
                  <span>优惠金额</span>
                  <span className="font-mono" style={{ color: "var(--color-ink)" }}>
                    <input
                      type="number"
                      min={0}
                      step="0.01"
                      value={form.discount_amount}
                      onChange={(e) => updateForm("discount_amount", e.target.value)}
                      disabled={readOnly || requireCustomerFirst}
                      placeholder="优惠金额"
                      className="input-ink order-line-control order-line-control-summary-money order-summary-input px-2 text-right"
                      style={{ width: "5rem", paddingLeft: "8px", paddingRight: "8px" }}
                    />
                  </span>
                </label>
                <label className="inline-flex items-center gap-1.5">
                  <span>实付金额</span>
                  <span className="font-mono" style={{ color: "var(--color-ink)" }}>
                    <input
                      type="number"
                      min={0}
                      step="0.01"
                      value={receivedAmountInputValue}
                      onChange={(e) => handleReceivedAmountChange(e.target.value)}
                      disabled={readOnly || requireCustomerFirst}
                      placeholder="实付金额"
                      className="input-ink order-line-control order-line-control-summary-money order-summary-input px-2 text-right"
                      style={{ width: "5rem", paddingLeft: "8px", paddingRight: "8px" }}
                    />
                  </span>
                </label>
                {readOnly || order?.order_no ? (
                  <span className="text-[11.5px]" style={{ color: "var(--color-ink-faint)" }}>
                    {order?.order_no ? `单号 ${order.order_no}` : "新建后自动生成单号"}
                  </span>
                ) : null}
              </div>
            </OrderDialogSummary>
            <div className="flex flex-wrap items-center justify-end gap-3">
            <button onClick={isPageMode ? handleReset : onClose} className="btn-outline">
              {resetLabel}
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
        </OrderDialogFooter>
    </OrderDialogShell>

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
                  <div className="min-w-0">
                    <div className="truncate text-[13px]" style={{ color: "var(--color-ink)" }}>
                      {item.label}
                    </div>
                    <div className="mt-1 text-[11px]" style={{ color: "var(--color-ink-muted)" }}>
                      {item.brand} · {item.vehicle_category}
                    </div>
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

      <OwnerProfileDrawer
        open={ownerProfileOpen && agencyPlateRows.length > 0}
        readOnly={readOnly}
        ownerProfile={form.ownerProfile}
        customerName={form.customer_name}
        customerLabel={customerLabel}
        matchedCustomer={selectedCounterpartyForCustomer}
        lookupLoading={
          Boolean(customerNameForLookup) &&
          counterpartyLookupQuery.isFetching
        }
        frameNumbers={agencyFrameNumbers}
        agencyItemCount={agencyPlateRows.length}
        ownerUploadError={ownerUploadError}
        onClose={() => setOwnerProfileOpen(false)}
        onChangeProfile={updateOwnerProfile}
        onUpload={handleOwnerIdCardUpload}
      />

      <CounterpartyQuickCreateDialog
        open={quickCustomerOpen}
        role={quickCounterpartyRole}
        initialName={quickCounterpartyInitialName}
        onClose={() => {
          setQuickCustomerOpen(false);
          setQuickCounterpartyInitialName("");
        }}
        onCreated={handleCounterpartyCreated}
      />

      {counterpartyDetail ? (
        <CounterpartyDetailDialog
          counterparty={counterpartyDetail}
          label={customerLabel}
          readOnly={readOnly}
          onClose={() => setCounterpartyDetail(null)}
          onSelect={handleCounterpartySelect}
        />
      ) : null}

      <AccountQuickCreateDialog
        open={quickAccountOpen}
        initialName={quickAccountInitialName}
        onClose={() => {
          setQuickAccountOpen(false);
          setQuickAccountInitialName("");
        }}
        onCreated={handleAccountCreated}
      />
    </>
  );
}

interface CounterpartySearchInputProps {
  value: string;
  role: CounterpartyRole;
  label: string;
  selectedCounterparty: Counterparty | null;
  canCreate: boolean;
  disabled: boolean;
  className?: string;
  placeholder: string;
  onChange: (value: string) => void;
  onSelect: (counterparty: Counterparty) => void;
  onCreate: (searchInput: string) => void;
  onOpenDetail: (counterparty: Counterparty) => void;
}

function CounterpartySearchInput({
  value,
  role,
  label,
  selectedCounterparty,
  canCreate,
  disabled,
  className,
  placeholder,
  onChange,
  onSelect,
  onCreate,
  onOpenDetail,
}: CounterpartySearchInputProps) {
  const [open, setOpen] = useState(false);
  const [dropdownFrame, setDropdownFrame] = useState<{ left: number; top: number; width: number } | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const deferredValue = useDeferredValue(value);
  const searchKeyword = deferredValue.trim();
  const hasSearchKeyword = searchKeyword.length > 0;
  const canShowDropdown = open && !disabled && hasSearchKeyword;
  const searchQuery = useQuery({
    queryKey: ["counterparty-search-input", role, searchKeyword],
    queryFn: () =>
      fetchCounterparties({
        role,
        status: "启用",
        search: searchKeyword,
        limit: 20,
      }),
    enabled: canShowDropdown,
    staleTime: 30_000,
  });
  const items = searchQuery.data?.items ?? [];

  useEffect(() => {
    if (!canShowDropdown) {
      setDropdownFrame(null);
      return;
    }

    function updateDropdownFrame() {
      const rect = inputRef.current?.getBoundingClientRect();
      if (!rect) return;
      setDropdownFrame({
        left: rect.left,
        top: rect.bottom + 4,
        width: rect.width,
      });
    }

    updateDropdownFrame();
    window.addEventListener("resize", updateDropdownFrame);
    window.addEventListener("scroll", updateDropdownFrame, true);
    return () => {
      window.removeEventListener("resize", updateDropdownFrame);
      window.removeEventListener("scroll", updateDropdownFrame, true);
    };
  }, [canShowDropdown, value]);

  function handleSelect(item: Counterparty) {
    onSelect(item);
    setOpen(false);
  }

  function handleCreate() {
    onCreate(value);
    setOpen(false);
  }

  const dropdown =
    canShowDropdown && dropdownFrame && typeof document !== "undefined"
      ? createPortal(
          <div
            className="max-h-72 overflow-auto py-1"
            style={{
              position: "fixed",
              left: dropdownFrame.left,
              top: dropdownFrame.top,
              width: dropdownFrame.width,
              zIndex: 9999,
              borderRadius: "var(--radius)",
              border: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface)",
              boxShadow: "var(--shadow-sm)",
            }}
          >
            {searchQuery.isLoading ? (
              <div className="flex items-center gap-2 px-3 py-2 text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                <Loader2 size={13} className="animate-spin" />
                搜索中
              </div>
            ) : items.length > 0 ? (
              items.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-2 px-2 py-1"
                >
                  <button
                    type="button"
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => handleSelect(item)}
                    className="min-w-0 flex-1 rounded-md px-2 py-1.5 text-left text-[13px] transition-colors hover:bg-[var(--color-surface-muted)]"
                    style={{ color: "var(--color-ink)" }}
                  >
                    <span className="block truncate font-medium">{item.name}</span>
                  </button>
                  <button
                    type="button"
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => onOpenDetail(item)}
                    className="btn-ghost h-7 px-2 text-[12px]"
                  >
                    详情
                  </button>
                </div>
              ))
            ) : (
              <div className="px-3 py-2 text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                暂无匹配{label}
              </div>
            )}
          </div>,
          document.body
        )
      : null;

  return (
    <div className="relative">
      <input
        ref={inputRef}
        value={value}
        onFocus={() => !disabled && setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 120)}
        onChange={(event) => {
          onChange(event.target.value);
          setOpen(true);
        }}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            setOpen(false);
            return;
          }
          if (event.key === "Enter" && hasSearchKeyword && items[0]) {
            event.preventDefault();
            handleSelect(items[0]);
          }
        }}
        disabled={disabled}
        placeholder={placeholder}
        className={`input-ink w-full pr-16 ${className ?? ""}`}
      />
      <div className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center gap-1">
        {selectedCounterparty ? (
          <button
            type="button"
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => onOpenDetail(selectedCounterparty)}
            className="btn-ghost h-7 w-7 rounded-full p-0"
            aria-label={`查看${label}详情`}
            title={`查看${label}详情`}
          >
            <Info size={14} />
          </button>
        ) : null}
        {canCreate && !selectedCounterparty ? (
          <button
            type="button"
            onMouseDown={(event) => event.preventDefault()}
            onClick={handleCreate}
            className="btn-ghost h-7 w-7 rounded-full p-0"
            aria-label={`新增${label}`}
            title={`新增${label}`}
          >
            <Plus size={15} />
          </button>
        ) : null}
      </div>

      {dropdown}
    </div>
  );
}

function CounterpartyDetailDialog({
  counterparty,
  label,
  readOnly,
  onClose,
  onSelect,
}: {
  counterparty: Counterparty;
  label: string;
  readOnly: boolean;
  onClose: () => void;
  onSelect: (counterparty: Counterparty) => void;
}) {
  const idCardFrontHref = safeExternalHref(counterparty.id_card_front_url);
  const idCardBackHref = safeExternalHref(counterparty.id_card_back_url);

  return (
    <div className="fixed inset-0 z-[150] overflow-y-auto px-4 py-6 animate-fade-in">
      <div
        className="absolute inset-0 backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={onClose}
      />
      <div className="relative flex min-h-full items-center justify-center">
        <div
          className="card-editorial flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-center justify-between gap-4 px-6 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div>
              <p className="label-caps mb-1">{label}资料</p>
              <h3 className="text-[19px] font-medium tracking-tight">{counterparty.name}</h3>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="btn-ghost h-8 w-8 rounded-full p-0"
              aria-label="关闭"
            >
              <X size={16} />
            </button>
          </div>

          <div className="overflow-auto px-6 py-5">
            <div className="grid gap-4 md:grid-cols-2">
              <CounterpartyDetailField label="姓名" value={counterparty.name} />
              <CounterpartyDetailField label="角色" value={counterparty.roles.join("、")} />
              <CounterpartyDetailField label="手机号" value={counterparty.phone || "—"} mono />
              <CounterpartyDetailField label="状态" value={counterparty.status} />
              <CounterpartyDetailField label="住址" value={counterparty.address || "—"} wide />
              <CounterpartyDetailField label="身份证号" value={counterparty.id_card_number || "—"} mono wide />
              <CounterpartyDetailField label="备注" value={counterparty.remark || "—"} wide />
            </div>

            <div className="mt-5 grid gap-4 md:grid-cols-2">
              <CounterpartyIdCardPreview title="身份证正面" href={idCardFrontHref} />
              <CounterpartyIdCardPreview title="身份证反面" href={idCardBackHref} />
            </div>
          </div>

          <div
            className="flex flex-wrap justify-end gap-2 px-6 py-4"
            style={{ borderTop: "1px solid var(--color-hairline)" }}
          >
            <button type="button" onClick={onClose} className="btn-ghost">
              关闭
            </button>
            {!readOnly ? (
              <button
                type="button"
                onClick={() => onSelect(counterparty)}
                className="btn-ink"
              >
                选择此{label}
              </button>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}

function CounterpartyDetailField({
  label,
  value,
  mono,
  wide,
}: {
  label: string;
  value: string;
  mono?: boolean;
  wide?: boolean;
}) {
  return (
    <div className={wide ? "md:col-span-2" : ""}>
      <div className="label-caps mb-1">{label}</div>
      <div
        className={`min-h-10 rounded-md px-3 py-2 text-[13px] ${mono ? "font-mono tabular-nums" : ""}`}
        style={{
          backgroundColor: "var(--color-surface-muted)",
          color: "var(--color-ink)",
          boxShadow: "inset 0 0 0 1px var(--color-hairline)",
        }}
      >
        {value}
      </div>
    </div>
  );
}

function CounterpartyIdCardPreview({ title, href }: { title: string; href: string | undefined }) {
  return (
    <div>
      <div className="label-caps mb-2">{title}</div>
      {href ? (
        <a
          href={href}
          target="_blank"
          rel="noreferrer"
          className="block overflow-hidden"
          style={{
            height: "150px",
            borderRadius: "var(--radius-lg)",
            border: "1px solid var(--color-hairline)",
            backgroundColor: "var(--color-surface-muted)",
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={href} alt={title} className="h-full w-full object-cover" />
        </a>
      ) : (
        <div
          className="flex h-[150px] items-center justify-center rounded-lg text-[12.5px]"
          style={{
            border: "1px dashed var(--color-hairline)",
            backgroundColor: "var(--color-surface-muted)",
            color: "var(--color-ink-faint)",
          }}
        >
          未上传
        </div>
      )}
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
        className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
        style={{ color: "var(--color-ink-faint)" }}
      />
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="input-ink w-full pr-9"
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

interface OwnerProfileDrawerProps {
  open: boolean;
  readOnly: boolean;
  ownerProfile: OwnerProfileDraft;
  customerName: string;
  customerLabel: string;
  matchedCustomer: Counterparty | null;
  lookupLoading: boolean;
  frameNumbers: string[];
  agencyItemCount: number;
  ownerUploadError: string | null;
  onClose: () => void;
  onChangeProfile: <K extends keyof OwnerProfileDraft>(key: K, value: OwnerProfileDraft[K]) => void;
  onUpload: (side: "front" | "back", file: File) => void | Promise<void>;
}

function OwnerProfileDrawer({
  open,
  readOnly,
  ownerProfile,
  customerName,
  customerLabel,
  matchedCustomer,
  lookupLoading,
  frameNumbers,
  agencyItemCount,
  ownerUploadError,
  onClose,
  onChangeProfile,
  onUpload,
}: OwnerProfileDrawerProps) {
  useEffect(() => {
    if (!open) return;
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [onClose, open]);

  if (!open) return null;

  const trimmedCustomer = customerName.trim();
  const showWarning = !trimmedCustomer
    ? `请先选择${customerLabel}，上牌资料需要绑定车主`
    : !matchedCustomer && !lookupLoading
      ? `未在「往来对象」中找到与「${trimmedCustomer}」完全一致的客户，已填资料暂不能同步到客户档案`
      : null;

  return createPortal(
    <>
      <div
        className="fixed inset-0 z-[140]"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="stock-out-owner-profile-title"
        className="fixed right-0 top-0 z-[150] flex h-full w-full max-w-[540px] flex-col"
        style={{
          backgroundColor: "var(--color-surface)",
          boxShadow: "var(--shadow-lg)",
        }}
      >
        <header
          className="flex flex-shrink-0 items-start justify-between gap-4 px-6 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <h2
              id="stock-out-owner-profile-title"
              className="font-display text-[20px] tracking-tight"
              style={{ color: "var(--color-ink)" }}
            >
              车主上牌资料
            </h2>
            <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
              资料适用于本单所有已勾选上牌的车辆
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="btn-ghost p-2"
            style={{ color: "var(--color-ink-muted)" }}
            aria-label="关闭车主上牌资料"
          >
            <X size={16} />
          </button>
        </header>

        <div className="flex-1 overflow-y-auto px-6 py-5">
          <div
            className="mb-5 rounded-lg px-4 py-3 text-[12px]"
            style={{
              border: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface-muted)",
              color: "var(--color-ink-muted)",
            }}
          >
            <div style={{ color: "var(--color-ink)" }}>
              已选择上牌{" "}
              <strong className="font-mono tabular-nums">
                {frameNumbers.length > 0 ? `${frameNumbers.length} 台` : `${agencyItemCount} 项`}
              </strong>
            </div>
            {frameNumbers.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {frameNumbers.slice(0, 6).map((frameNumber) => (
                  <span
                    key={frameNumber}
                    className="pill pill-accent font-mono tabular-nums"
                    title={frameNumber}
                  >
                    {frameNumber.length > 14 ? `…${frameNumber.slice(-12)}` : frameNumber}
                  </span>
                ))}
                {frameNumbers.length > 6 ? (
                  <span className="pill font-mono tabular-nums">+{frameNumbers.length - 6}</span>
                ) : null}
              </div>
            ) : (
              <div className="mt-1">尚未选择车架号</div>
            )}
          </div>

          {showWarning ? (
            <div
              className="mb-4 rounded-md px-3 py-2 text-[12px]"
              style={{
                backgroundColor: "var(--color-warning-wash, var(--color-surface))",
                color: "var(--color-warning, var(--color-ink-muted))",
                border: "1px solid var(--color-hairline)",
              }}
            >
              {showWarning}
            </div>
          ) : null}

          <div className="grid gap-4 md:grid-cols-2">
            <OwnerField label="车主姓名" wide>
              <input
                value={trimmedCustomer || ""}
                readOnly
                disabled
                className="input-ink order-line-control order-line-control-fill"
                placeholder="同出库单客户"
              />
            </OwnerField>
            <OwnerField label="手机号">
              <input
                value={ownerProfile.phone}
                onChange={(e) => onChangeProfile("phone", sanitizePhoneInput(e.target.value))}
                disabled={readOnly || !matchedCustomer}
                inputMode="numeric"
                maxLength={11}
                className="input-ink order-line-control order-line-control-fill font-mono tabular-nums"
                placeholder="11 位手机号"
              />
            </OwnerField>
            <OwnerField label="身份证号">
              <input
                value={ownerProfile.id_card_number}
                onChange={(e) => onChangeProfile("id_card_number", sanitizeIdCardInput(e.target.value))}
                disabled={readOnly || !matchedCustomer}
                maxLength={18}
                autoCapitalize="characters"
                className="input-ink order-line-control order-line-control-fill font-mono tabular-nums uppercase"
                placeholder="18 位身份证号码（末位允许 X）"
              />
            </OwnerField>
            <OwnerField label="住址" wide>
              <input
                value={ownerProfile.address}
                onChange={(e) => onChangeProfile("address", e.target.value)}
                disabled={readOnly || !matchedCustomer}
                className="input-ink order-line-control order-line-control-fill"
                placeholder="详细地址"
              />
            </OwnerField>
            <OwnerField label="身份证正面" wide>
              <IdCardUpload
                url={ownerProfile.id_card_front_url}
                disabled={readOnly || !matchedCustomer}
                onPick={(file) => onUpload("front", file)}
              />
            </OwnerField>
            <OwnerField label="身份证反面" wide>
              <IdCardUpload
                url={ownerProfile.id_card_back_url}
                disabled={readOnly || !matchedCustomer}
                onPick={(file) => onUpload("back", file)}
              />
            </OwnerField>
          </div>

          {ownerUploadError ? (
            <p className="mt-4 text-[12px]" style={{ color: "var(--color-danger)" }}>
              {ownerUploadError}
            </p>
          ) : null}
        </div>

        <footer
          className="flex flex-shrink-0 items-center justify-between gap-4 px-6 py-4"
          style={{ borderTop: "1px solid var(--color-hairline)" }}
        >
          {!readOnly ? (
            <span className="text-[11.5px]" style={{ color: "var(--color-ink-faint)" }}>
              资料随出库单保存并同步到客户档案
            </span>
          ) : <span />}
          <button type="button" onClick={onClose} className="btn-ink">
            {readOnly ? "关闭" : "完成"}
          </button>
        </footer>
      </aside>
    </>,
    document.body
  );
}

function OwnerField({
  label,
  wide,
  children,
}: {
  label: string;
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={`flex flex-col gap-1.5 ${wide ? "md:col-span-2" : ""}`}>
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}

function IdCardUpload({
  url,
  disabled,
  onPick,
}: {
  url: string;
  disabled: boolean;
  onPick: (file: File) => void | Promise<void>;
}) {
  const safeHref = safeExternalHref(url);
  return (
    <div className="flex flex-wrap items-center gap-3">
      {safeHref ? (
        <a
          href={safeHref}
          target="_blank"
          rel="noreferrer"
          title="点击查看原图"
          className="block overflow-hidden transition-shadow hover:shadow-md"
          style={{
            width: "128px",
            height: "80px",
            borderRadius: "var(--radius-md)",
            border: "1px solid var(--color-hairline)",
            backgroundColor: "var(--color-surface)",
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={safeHref}
            alt="身份证"
            className="h-full w-full object-cover"
            loading="lazy"
          />
        </a>
      ) : (
        <div
          className="flex items-center justify-center text-[11.5px]"
          style={{
            width: "128px",
            height: "80px",
            borderRadius: "var(--radius-md)",
            border: "1px dashed var(--color-hairline)",
            color: "var(--color-ink-faint)",
            backgroundColor: "var(--color-surface)",
          }}
        >
          未上传
        </div>
      )}
      <label
        className={`btn-outline cursor-pointer text-[12px] ${disabled ? "pointer-events-none opacity-50" : ""}`}
      >
        {safeHref ? "重新上传" : "上传"}
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="hidden"
          disabled={disabled}
          onChange={async (e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            await onPick(file);
            e.target.value = "";
          }}
        />
      </label>
    </div>
  );
}
