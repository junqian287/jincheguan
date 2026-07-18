"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Loader2,
  PackageMinus,
  Search,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import {
  confirmNewStockOutOrder,
  fetchStockOutFrameOptions,
  fetchStockOutProductOptions,
  fetchStockOutVehicleOptions,
} from "@/features/sales/stock-out/api/stock-out";
import {
  STOCK_OUT_FRAME_OPTIONS_KEY,
  STOCK_OUT_ORDERS_KEY,
  STOCK_OUT_PRODUCT_OPTIONS_KEY,
  STOCK_OUT_STATS_KEY,
  STOCK_OUT_VEHICLE_OPTIONS_KEY,
  useStockOutMeta,
  useStockOutOrders,
} from "@/features/sales/stock-out/hooks/useStockOutOrders";
import { useStockOutPlateHandlingPreference } from "@/features/sales/stock-out/lib/plateHandlingPreference";
import type {
  PlateHandlingType,
  StockOutOrderDetail,
} from "@/features/sales/stock-out/types/stock-out";
import { STOCK_STATS_KEY, VEHICLES_KEY } from "@/features/catalog/inventory/hooks/useVehicles";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn, formatPrice } from "@/shared/lib/utils";

const BUSINESS_TYPE = "零售" as const;

export function MobileSalesStockOutPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canManageSales = hasPermission(user, "sales.manage");
  const [plateHandlingEnabled] = useStockOutPlateHandlingPreference(user);
  const currentHandlerName = user?.real_name?.trim() || user?.username?.trim() || "";

  const metaQuery = useStockOutMeta(BUSINESS_TYPE);
  const ordersQuery = useStockOutOrders({
    outbound_type: BUSINESS_TYPE,
    limit: 5,
  });

  const customers = metaQuery.data?.customers ?? [];
  const warehouses = useMemo(() => metaQuery.data?.warehouses ?? [], [metaQuery.data?.warehouses]);
  const accounts = useMemo(() => metaQuery.data?.accounts ?? [], [metaQuery.data?.accounts]);

  const [customerName, setCustomerName] = useState("");
  const [warehouseName, setWarehouseName] = useState("");
  const [accountId, setAccountId] = useState("");
  const [vehicleSearch, setVehicleSearch] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [skuId, setSkuId] = useState("");
  const [frameNumber, setFrameNumber] = useState("");
  const [unitPrice, setUnitPrice] = useState("");
  const [receivedAmount, setReceivedAmount] = useState("");
  const [plateHandling, setPlateHandling] = useState<PlateHandlingType>("none");
  const [lastConfirmed, setLastConfirmed] = useState<StockOutOrderDetail | null>(null);

  const hasCustomer = Boolean(customerName.trim());
  const vehicleOptionsQuery = useQuery({
    queryKey: [STOCK_OUT_VEHICLE_OPTIONS_KEY, "mobile", vehicleSearch.trim()],
    queryFn: () => fetchStockOutVehicleOptions(vehicleSearch.trim() || undefined, 80),
    enabled: canManageSales && hasCustomer,
    staleTime: 30_000,
  });
  const productOptionsQuery = useQuery({
    queryKey: [STOCK_OUT_PRODUCT_OPTIONS_KEY, "mobile", vehicleId],
    queryFn: () => fetchStockOutProductOptions(vehicleId),
    enabled: canManageSales && hasCustomer && Boolean(vehicleId),
    staleTime: 30_000,
  });
  const frameOptionsQuery = useQuery({
    queryKey: [STOCK_OUT_FRAME_OPTIONS_KEY, "mobile", skuId, warehouseName.trim()],
    queryFn: () => fetchStockOutFrameOptions(skuId, warehouseName.trim()),
    enabled: canManageSales && hasCustomer && Boolean(skuId) && Boolean(warehouseName.trim()),
    staleTime: 10_000,
  });

  const vehicleOptions = useMemo(
    () => (vehicleOptionsQuery.data ?? []).filter((item) => item.available !== false),
    [vehicleOptionsQuery.data]
  );
  const productOptions = useMemo(
    () => (productOptionsQuery.data ?? []).filter((item) => item.available !== false),
    [productOptionsQuery.data]
  );
  const selectedVehicle = vehicleOptions.find((item) => item.vehicle_id === vehicleId) ?? null;
  const selectedProduct = productOptions.find((item) => item.sku_id === skuId) ?? null;
  const frameOptions = useMemo(
    () => frameOptionsQuery.data?.available_frame_numbers ?? [],
    [frameOptionsQuery.data?.available_frame_numbers]
  );
  const requiresFrame = requiresFrameNumberTracking(selectedProduct?.vehicle_category);
  const parsedUnitPrice = parseMoney(unitPrice);
  const parsedReceivedAmount =
    receivedAmount.trim() === "" ? parsedUnitPrice : parseMoney(receivedAmount);

  useEffect(() => {
    if (!warehouseName && warehouses.length > 0) {
      setWarehouseName(warehouses[0]);
    }
  }, [warehouseName, warehouses]);

  useEffect(() => {
    if (!vehicleId && vehicleOptions.length > 0) {
      setVehicleId(vehicleOptions[0].vehicle_id);
    }
  }, [vehicleId, vehicleOptions]);

  useEffect(() => {
    if (!vehicleId) return;
    if (selectedVehicle) {
      setVehicleSearch(selectedVehicle.label);
    }
  }, [selectedVehicle, vehicleId]);

  useEffect(() => {
    if (!skuId && productOptions.length > 0) {
      const first = productOptions[0];
      setSkuId(first.sku_id);
      setUnitPrice(first.default_unit_price ?? "");
      setFrameNumber("");
      setPlateHandling("none");
    }
  }, [productOptions, skuId]);

  useEffect(() => {
    if (!selectedProduct) return;
    if (!unitPrice && selectedProduct.default_unit_price) {
      setUnitPrice(selectedProduct.default_unit_price);
    }
  }, [selectedProduct, unitPrice]);

  useEffect(() => {
    if (!skuId || !frameNumber) return;
    if (frameOptions.length > 0 && !frameOptions.includes(frameNumber)) {
      setFrameNumber("");
    }
  }, [frameNumber, frameOptions, skuId]);

  const confirmMutation = useMutation({
    mutationFn: confirmNewStockOutOrder,
    onSuccess: (detail) => {
      setLastConfirmed(detail);
      setFrameNumber("");
      setReceivedAmount("");
      void queryClient.invalidateQueries({ queryKey: [STOCK_OUT_ORDERS_KEY] });
      void queryClient.invalidateQueries({ queryKey: [STOCK_OUT_STATS_KEY] });
      void queryClient.invalidateQueries({ queryKey: [STOCK_OUT_VEHICLE_OPTIONS_KEY] });
      void queryClient.invalidateQueries({ queryKey: [STOCK_OUT_PRODUCT_OPTIONS_KEY] });
      void queryClient.invalidateQueries({ queryKey: [STOCK_OUT_FRAME_OPTIONS_KEY] });
      void queryClient.invalidateQueries({ queryKey: [VEHICLES_KEY] });
      void queryClient.invalidateQueries({ queryKey: [STOCK_STATS_KEY] });
      toast.success(`出库已确认：${detail.order_no}`);
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  function resetVehicleSelection() {
    setVehicleId("");
    setSkuId("");
    setFrameNumber("");
    setUnitPrice("");
    setPlateHandling("none");
  }

  function handleVehicleSearch(value: string) {
    setVehicleSearch(value);
    resetVehicleSelection();
  }

  function handleVehicleSelect(nextVehicleId: string) {
    setVehicleId(nextVehicleId);
    setSkuId("");
    setFrameNumber("");
    setUnitPrice("");
    setPlateHandling("none");
  }

  function handleSkuSelect(nextSkuId: string) {
    const product = productOptions.find((item) => item.sku_id === nextSkuId);
    setSkuId(nextSkuId);
    setFrameNumber("");
    setPlateHandling("none");
    setUnitPrice(product?.default_unit_price ?? "");
  }

  function validateBeforeConfirm() {
    if (!canManageSales) return "暂无销售出库权限";
    if (!customerName.trim()) return "请先选择客户";
    if (!warehouseName.trim()) return "请选择出库仓库";
    if (!skuId || !selectedProduct) return "请选择出库车型和颜色";
    if (requiresFrame && !frameNumber) return "请选择可出库车架号";
    if (parsedUnitPrice == null || parsedUnitPrice < 0) return "请输入正确售价";
    if (parsedReceivedAmount == null || parsedReceivedAmount < 0) return "请输入正确实收金额";
    if (parsedReceivedAmount > parsedUnitPrice) return "实收金额不能大于售价";
    if (parsedReceivedAmount > 0 && !accountId) return "收款时必须选择收款账户";
    if (plateHandlingEnabled && requiresFrame && plateHandling === "none") {
      return "请选择上牌方式：代办或自办";
    }
    return null;
  }

  function handleConfirm() {
    const error = validateBeforeConfirm();
    if (error) {
      toast.error(error);
      return;
    }
    if (!selectedProduct || parsedUnitPrice == null || parsedReceivedAmount == null) return;

    const agency = plateHandlingEnabled && plateHandling === "agency";
    const self = plateHandlingEnabled && plateHandling === "self";

    confirmMutation.mutate({
      outbound_type: "零售",
      outbound_at: new Date().toISOString(),
      customer_name: customerName.trim(),
      account_id: accountId || undefined,
      handler_name: currentHandlerName || undefined,
      warehouse_name: warehouseName.trim(),
      total_amount: parsedUnitPrice,
      received_amount: parsedReceivedAmount,
      items: [
        {
          sku_id: selectedProduct.sku_id,
          quantity: 1,
          unit_price: parsedUnitPrice,
          frame_numbers: requiresFrame ? [frameNumber] : [],
          vehicle_unit_inputs: requiresFrame
            ? [
                {
                  needs_plate: agency,
                  needs_inspection: agency,
                  plate_handling_type: agency ? "agency" : self ? "self" : "none",
                },
              ]
            : [],
        },
      ],
    });
  }

  if (!canManageSales) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice
          icon={<AlertTriangle size={22} />}
          title="暂无销售出库权限"
          text="请联系管理员开通销售出库权限后再使用手机端出库。"
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <section className="space-y-3">
        <div className="px-1">
          <h1 className="text-[20px] font-semibold text-[#111827]">销售出库</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">客户优先，按仓库选择可出库车架号</div>
        </div>

      </section>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <SectionTitle icon={<PackageMinus size={17} />} title="快速出库" />

        <MobileSelect
          label="客户"
          value={customerName}
          onChange={(value) => {
            setCustomerName(value);
            setAccountId("");
            resetVehicleSelection();
          }}
          placeholder={metaQuery.isLoading ? "加载客户中" : "请选择客户"}
          options={customers.map((item) => ({ value: item, label: item }))}
        />

        {!hasCustomer ? (
          <div className="rounded-xl bg-[#f8fafc] p-3 text-[13px] text-[#64748b]">
            先选择客户后，再选择仓库、车型、颜色和车架号。
          </div>
        ) : null}

        <div className={cn("space-y-3", !hasCustomer && "pointer-events-none opacity-45")}>
          <div className="grid grid-cols-2 gap-2">
            <MobileSelect
              label="仓库"
              value={warehouseName}
              onChange={(value) => {
                setWarehouseName(value);
                setFrameNumber("");
              }}
              placeholder="请选择仓库"
              options={warehouses.map((item) => ({ value: item, label: item }))}
            />
            <MobileSelect
              label="收款账户"
              value={accountId}
              onChange={setAccountId}
              placeholder="未收款可不选"
              options={accounts.map((item) => ({
                value: item.id,
                label: `${item.name} · ${item.account_type}`,
              }))}
            />
          </div>

          <label className="block">
            <span className="mb-1 block text-[12px] font-medium text-[#64748b]">车型搜索</span>
            <div className="flex h-11 items-center gap-2 rounded-xl border border-[#e5e7eb] bg-white px-3">
              <Search size={16} className="text-[#94a3b8]" />
              <input
                value={vehicleSearch}
                onChange={(event) => handleVehicleSearch(event.target.value)}
                placeholder="输入车型、品牌、规格"
                className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#94a3b8]"
              />
            </div>
          </label>

          <MobileSelect
            label="车型"
            value={vehicleId}
            onChange={handleVehicleSelect}
            placeholder={vehicleOptionsQuery.isLoading ? "加载车型中" : "请选择车型"}
            options={vehicleOptions.map((item) => ({
              value: item.vehicle_id,
              label: item.label,
              description: item.default_unit_price ? `默认售价 ¥${formatPrice(item.default_unit_price)}` : undefined,
            }))}
          />

          <MobileSelect
            label="颜色 / SKU"
            value={skuId}
            onChange={handleSkuSelect}
            placeholder={productOptionsQuery.isLoading ? "加载颜色中" : "请选择颜色"}
            options={productOptions.map((item) => ({
              value: item.sku_id,
              label: item.color || "标准款",
              description: `库存 ${item.current_stock} · 车架号 ${item.tracked_stock}`,
            }))}
          />

          {requiresFrame ? (
            <MobileSelect
              label="车架号"
              value={frameNumber}
              onChange={setFrameNumber}
              placeholder={frameOptionsQuery.isLoading ? "加载车架号中" : "请选择车架号"}
              options={frameOptions.map((item) => ({ value: item, label: item }))}
              mono
            />
          ) : null}

          <div className="grid grid-cols-2 gap-2">
            <MobileMoneyInput
              label="售价"
              value={unitPrice}
              onChange={(value) => {
                setUnitPrice(value);
                if (!receivedAmount) setReceivedAmount(value);
              }}
            />
            <MobileMoneyInput
              label="实收"
              value={receivedAmount}
              onChange={setReceivedAmount}
              placeholder={unitPrice || "0"}
            />
          </div>

          {plateHandlingEnabled && requiresFrame ? (
            <div>
              <span className="mb-2 block text-[12px] font-medium text-[#64748b]">上牌方式</span>
              <div className="grid grid-cols-2 gap-2">
                <PlateButton
                  label="代办"
                  active={plateHandling === "agency"}
                  onClick={() => setPlateHandling("agency")}
                />
                <PlateButton
                  label="自办"
                  active={plateHandling === "self"}
                  onClick={() => setPlateHandling("self")}
                />
              </div>
            </div>
          ) : null}

          {selectedProduct ? (
            <div className="rounded-xl bg-[#f8fafc] p-3 text-[12px] leading-5 text-[#64748b]">
              <div>{selectedProduct.brand} {selectedProduct.model_name}</div>
              <div>{[selectedProduct.vehicle_category, selectedProduct.vehicle_type, selectedProduct.battery_spec].filter(Boolean).join(" · ")}</div>
              <div>当前仓库可出库车架号：{requiresFrame ? frameOptions.length : "无需车架号"}</div>
            </div>
          ) : null}
        </div>
      </section>

      {lastConfirmed ? (
        <section className="rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] p-4 text-[13px] text-[#166534]">
          <div className="flex items-center gap-2 font-semibold">
            <CheckCircle2 size={17} />
            最近确认：{lastConfirmed.order_no}
          </div>
          <div className="mt-2">{lastConfirmed.customer_name || "未记录客户"} · {lastConfirmed.total_quantity} 台 · ¥{formatPrice(lastConfirmed.total_amount)}</div>
        </section>
      ) : null}

      <section className="space-y-3">
        <h2 className="px-1 text-[16px] font-semibold text-[#111827]">近期出库</h2>
        {ordersQuery.isLoading ? <ListNotice text="正在加载近期出库..." /> : null}
        {ordersQuery.error ? <ListNotice text={errorMessage(ordersQuery.error)} tone="danger" /> : null}
        {!ordersQuery.isLoading && !ordersQuery.error && (ordersQuery.data?.items.length ?? 0) === 0 ? (
          <ListNotice text="暂无销售出库单" />
        ) : null}
        {(ordersQuery.data?.items ?? []).map((order) => (
          <article key={order.id} className="rounded-xl border border-[#e5e7eb] bg-white p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="font-mono text-[12px] text-[#64748b]">{order.order_no}</div>
                <div className="mt-1 truncate text-[15px] font-semibold text-[#111827]">
                  {order.customer_name || "未记录客户"}
                </div>
              </div>
              <span className="rounded-full bg-[#eef2ff] px-2.5 py-1 text-[12px] font-medium text-[#3730a3]">
                {order.status}
              </span>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-2 text-[12px]">
              <SmallMetric label="数量" value={`${order.total_quantity} 台`} />
              <SmallMetric label="金额" value={`¥${formatPrice(order.total_amount)}`} />
              <SmallMetric label="仓库" value={order.warehouse_name} />
            </div>
          </article>
        ))}
      </section>

      <div className="sticky bottom-[calc(env(safe-area-inset-bottom)+74px)] z-10 -mx-4 bg-gradient-to-t from-[#f6f7f9] via-[#f6f7f9] to-transparent px-4 pb-2 pt-6">
        <button
          type="button"
          onClick={handleConfirm}
          disabled={confirmMutation.isPending}
          className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#111827] text-[14px] font-semibold text-white shadow-[0_8px_22px_rgba(17,24,39,0.18)] disabled:cursor-not-allowed disabled:bg-[#94a3b8]"
        >
          {confirmMutation.isPending ? <Loader2 size={17} className="animate-spin" /> : <PackageMinus size={17} />}
          确认出库
        </button>
      </div>
    </div>
  );
}

function requiresFrameNumberTracking(vehicleCategory: string | null | undefined) {
  return vehicleCategory === "三轮车" || vehicleCategory === "两轮车";
}

function parseMoney(value: string) {
  if (!value.trim()) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function SmallMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f8fafc] px-2.5 py-2">
      <div className="text-[#94a3b8]">{label}</div>
      <div className="mt-0.5 truncate font-medium text-[#111827]">{value}</div>
    </div>
  );
}

function SectionTitle({ icon, title }: { icon: React.ReactNode; title: string }) {
  return (
    <div className="flex items-center gap-2 text-[16px] font-semibold text-[#111827]">
      {icon}
      {title}
    </div>
  );
}

function MobileSelect({
  label,
  value,
  options,
  placeholder,
  mono = false,
  onChange,
}: {
  label: string;
  value: string;
  options: Array<{ value: string; label: string; description?: string }>;
  placeholder: string;
  mono?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-[12px] font-medium text-[#64748b]">{label}</span>
      <div className="relative">
        <select
          value={value}
          onChange={(event) => onChange(event.target.value)}
          className={cn(
            "h-11 w-full appearance-none rounded-xl border border-[#e5e7eb] bg-white px-3 pr-9 text-[14px] text-[#111827] outline-none focus:border-[#111827]",
            mono && "font-mono"
          )}
        >
          <option value="">{placeholder}</option>
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.description ? `${option.label}｜${option.description}` : option.label}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#94a3b8]" size={16} />
      </div>
    </label>
  );
}

function MobileMoneyInput({
  label,
  value,
  placeholder = "0",
  onChange,
}: {
  label: string;
  value: string;
  placeholder?: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-[12px] font-medium text-[#64748b]">{label}</span>
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        inputMode="decimal"
        placeholder={placeholder}
        className="h-11 w-full rounded-xl border border-[#e5e7eb] bg-white px-3 text-[14px] text-[#111827] outline-none placeholder:text-[#94a3b8] focus:border-[#111827]"
      />
    </label>
  );
}

function PlateButton({
  label,
  active,
  onClick,
}: {
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "h-10 rounded-xl border text-[13px] font-medium",
        active ? "border-[#111827] bg-[#111827] text-white" : "border-[#e5e7eb] bg-white text-[#475569]"
      )}
    >
      {label}
    </button>
  );
}

function Notice({
  icon,
  title,
  text,
}: {
  icon: React.ReactNode;
  title: string;
  text: string;
}) {
  return (
    <div className="w-full rounded-xl border border-[#fed7aa] bg-[#fff7ed] p-5 text-center text-[#9a3412]">
      <div className="mx-auto flex justify-center">{icon}</div>
      <h1 className="mt-3 text-[17px] font-semibold">{title}</h1>
      <p className="mt-2 text-[13px] leading-6">{text}</p>
    </div>
  );
}

function ListNotice({
  text,
  tone = "muted",
}: {
  text: string;
  tone?: "muted" | "danger";
}) {
  return (
    <div
      className={cn(
        "rounded-xl border px-4 py-6 text-center text-[13px]",
        tone === "danger"
          ? "border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]"
          : "border-dashed border-[#cbd5e1] bg-white text-[#64748b]"
      )}
    >
      {text}
    </div>
  );
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "加载失败";
}
