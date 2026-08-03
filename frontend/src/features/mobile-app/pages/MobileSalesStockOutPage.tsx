"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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
import {
  MaterialSymbol,
  MobileButton,
  MobilePageIntro,
  MobileSectionHeading,
  MobileState,
  MobileStatusPill,
  MobileSurface,
} from "@/features/mobile-app/components/MobileUi";

const BUSINESS_TYPE = "零售" as const;
const STEP_LABELS = ["客户", "车辆", "收款", "确认"];

export function MobileSalesStockOutPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canManageSales = hasPermission(user, "sales.manage");
  const [plateHandlingEnabled] = useStockOutPlateHandlingPreference(user);
  const currentHandlerName = user?.real_name?.trim() || user?.username?.trim() || "";
  const metaQuery = useStockOutMeta(BUSINESS_TYPE, canManageSales);
  const ordersQuery = useStockOutOrders({ outbound_type: BUSINESS_TYPE, limit: 3 }, canManageSales);

  const customers = metaQuery.data?.customers ?? [];
  const warehouses = useMemo(() => metaQuery.data?.warehouses ?? [], [metaQuery.data?.warehouses]);
  const accounts = useMemo(() => metaQuery.data?.accounts ?? [], [metaQuery.data?.accounts]);

  const [step, setStep] = useState(1);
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
  const [formError, setFormError] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState<StockOutOrderDetail | null>(null);

  const vehicleOptionsQuery = useQuery({
    queryKey: [STOCK_OUT_VEHICLE_OPTIONS_KEY, "mobile", vehicleSearch.trim()],
    queryFn: () => fetchStockOutVehicleOptions(vehicleSearch.trim() || undefined, 80),
    enabled: canManageSales && step >= 2 && Boolean(customerName.trim()),
    staleTime: 30_000,
  });
  const productOptionsQuery = useQuery({
    queryKey: [STOCK_OUT_PRODUCT_OPTIONS_KEY, "mobile", vehicleId],
    queryFn: () => fetchStockOutProductOptions(vehicleId),
    enabled: canManageSales && Boolean(vehicleId),
    staleTime: 30_000,
  });
  const frameOptionsQuery = useQuery({
    queryKey: [STOCK_OUT_FRAME_OPTIONS_KEY, "mobile", skuId, warehouseName.trim()],
    queryFn: () => fetchStockOutFrameOptions(skuId, warehouseName.trim()),
    enabled: canManageSales && Boolean(skuId) && Boolean(warehouseName.trim()),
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
  const selectedAccount = accounts.find((item) => item.id === accountId) ?? null;
  const frameOptions = useMemo(
    () => frameOptionsQuery.data?.available_frame_numbers ?? [],
    [frameOptionsQuery.data?.available_frame_numbers]
  );
  const requiresFrame = requiresFrameNumberTracking(selectedProduct?.vehicle_category);
  const parsedUnitPrice = parseMoney(unitPrice);
  const parsedReceivedAmount =
    receivedAmount.trim() === "" ? parsedUnitPrice : parseMoney(receivedAmount);

  useEffect(() => {
    if (!warehouseName && warehouses.length === 1) setWarehouseName(warehouses[0]);
  }, [warehouseName, warehouses]);

  useEffect(() => {
    if (!skuId || !frameNumber) return;
    if (frameOptions.length > 0 && !frameOptions.includes(frameNumber)) setFrameNumber("");
  }, [frameNumber, frameOptions, skuId]);

  const confirmMutation = useMutation({
    mutationFn: confirmNewStockOutOrder,
    onSuccess: (detail) => {
      setConfirmed(detail);
      setStep(5);
      setFormError(null);
      for (const key of [
        STOCK_OUT_ORDERS_KEY,
        STOCK_OUT_STATS_KEY,
        STOCK_OUT_VEHICLE_OPTIONS_KEY,
        STOCK_OUT_PRODUCT_OPTIONS_KEY,
        STOCK_OUT_FRAME_OPTIONS_KEY,
        VEHICLES_KEY,
        STOCK_STATS_KEY,
      ]) {
        void queryClient.invalidateQueries({ queryKey: [key] });
      }
      toast.success(`出库已确认：${detail.order_no}`);
    },
    onError: (error: Error) => {
      setFormError(error.message);
      toast.error(error.message);
    },
  });

  function resetVehicleSelection() {
    setVehicleId("");
    setSkuId("");
    setFrameNumber("");
    setUnitPrice("");
    setReceivedAmount("");
    setPlateHandling("none");
  }

  function validateStep(targetStep: number) {
    if (targetStep === 1 && !customerName.trim()) return "请选择客户后继续";
    if (targetStep === 2) {
      if (!warehouseName.trim()) return "请选择出库仓库";
      if (!vehicleId || !selectedVehicle) return "请明确选择一个车型";
      if (!skuId || !selectedProduct) return "请选择颜色 / SKU";
      if (requiresFrame && !frameNumber) return "请选择可出库车架号";
    }
    if (targetStep === 3) {
      if (parsedUnitPrice == null || parsedUnitPrice < 0) return "请输入正确售价";
      if (parsedReceivedAmount == null || parsedReceivedAmount < 0) return "请输入正确实收金额";
      if (parsedReceivedAmount > parsedUnitPrice) return "实收金额不能大于售价";
      if (parsedReceivedAmount > 0 && !accountId) return "收款时必须选择收款账户";
      if (plateHandlingEnabled && requiresFrame && plateHandling === "none") {
        return "请选择上牌方式";
      }
    }
    return null;
  }

  function goNext() {
    const error = validateStep(step);
    if (error) {
      setFormError(error);
      return;
    }
    setFormError(null);
    setStep((value) => Math.min(value + 1, 4));
  }

  function handleSkuSelect(nextSkuId: string) {
    const product = productOptions.find((item) => item.sku_id === nextSkuId);
    setSkuId(nextSkuId);
    setFrameNumber("");
    setPlateHandling("none");
    setUnitPrice(product?.default_unit_price ?? "");
    setReceivedAmount(product?.default_unit_price ?? "");
  }

  function handleConfirm() {
    const error = validateStep(1) || validateStep(2) || validateStep(3);
    if (error) {
      setFormError(error);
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
            ? [{
                needs_plate: agency,
                needs_inspection: agency,
                plate_handling_type: agency ? "agency" : self ? "self" : "none",
              }]
            : [],
        },
      ],
    });
  }

  function startNextOrder() {
    setStep(1);
    setCustomerName("");
    setWarehouseName(warehouses.length === 1 ? warehouses[0] : "");
    setAccountId("");
    setVehicleSearch("");
    resetVehicleSelection();
    setConfirmed(null);
    setFormError(null);
  }

  if (!canManageSales) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <MobileState
          icon="lock"
          title="暂无销售出库权限"
          text="请联系管理员开通销售出库权限后再使用手机端出库。"
          tone="warning"
        />
      </div>
    );
  }

  if (step === 5 && confirmed) {
    return <StockOutSuccess detail={confirmed} onNext={startNextOrder} />;
  }

  return (
    <div className="space-y-4">
      <MobilePageIntro
        eyebrow="零售整车"
        title="销售出库"
        description="按客户、车辆、收款、确认四步完成出库。"
      />
      <StepIndicator step={step} />

      {formError ? (
        <div role="alert" className="flex gap-2 rounded-[12px] border border-[#f1c9c5] bg-[#fff5f4] p-3 text-[12px] text-[#a83d37]">
          <MaterialSymbol name="error" size={19} />
          <span>{formError}</span>
        </div>
      ) : null}

      {step === 1 ? (
        <MobileSurface className="space-y-4 p-4">
          <MobileSectionHeading title="选择客户" meta={`${customers.length} 位往来客户`} />
          <Field label="客户">
            <MobileSelect
              value={customerName}
              onChange={(value) => {
                setCustomerName(value);
                setAccountId("");
                resetVehicleSelection();
              }}
              placeholder={metaQuery.isLoading ? "加载客户中" : "请选择客户"}
              options={customers.map((item) => ({ value: item, label: item }))}
            />
          </Field>
          <div className="rounded-[12px] bg-[#f5f7fa] p-3 text-[11px] leading-5 text-[#667085]">
            客户来自系统往来对象。需要新增客户时，请先在“业务 → 往来对象”中建立。
          </div>
          <RecentOrders query={ordersQuery} />
        </MobileSurface>
      ) : null}

      {step === 2 ? (
        <MobileSurface className="space-y-4 p-4">
          <MobileSectionHeading title="选择出库车辆" meta={customerName} />
          <Field label="出库仓库">
            <MobileSelect
              value={warehouseName}
              onChange={(value) => {
                setWarehouseName(value);
                setFrameNumber("");
              }}
              placeholder="请选择仓库"
              options={warehouses.map((item) => ({ value: item, label: item }))}
            />
          </Field>
          <Field label="搜索车型">
            <label className="flex h-11 items-center gap-2 rounded-[10px] border border-[#dfe4eb] bg-white px-3">
              <MaterialSymbol name="search" size={19} className="text-[#8a93a3]" />
              <input
                value={vehicleSearch}
                onChange={(event) => {
                  setVehicleSearch(event.target.value);
                  resetVehicleSelection();
                }}
                placeholder="品牌、车型或规格"
                className="min-w-0 flex-1 bg-transparent text-[14px] outline-none"
              />
            </label>
          </Field>
          <Field label="车型">
            <MobileSelect
              value={vehicleId}
              onChange={(value) => {
                setVehicleId(value);
                setSkuId("");
                setFrameNumber("");
                setUnitPrice("");
                setReceivedAmount("");
              }}
              placeholder={vehicleOptionsQuery.isLoading ? "加载车型中" : "请明确选择车型"}
              options={vehicleOptions.map((item) => ({
                value: item.vehicle_id,
                label: item.label,
              }))}
            />
          </Field>
          <Field label="颜色 / SKU">
            <MobileSelect
              value={skuId}
              onChange={handleSkuSelect}
              placeholder={productOptionsQuery.isLoading ? "加载颜色中" : "请选择颜色"}
              options={productOptions.map((item) => ({
                value: item.sku_id,
                label: `${item.color || "标准款"} · 库存 ${item.current_stock}`,
              }))}
            />
          </Field>
          {requiresFrame ? (
            <Field label="车架号">
              <MobileSelect
                value={frameNumber}
                onChange={setFrameNumber}
                placeholder={frameOptionsQuery.isLoading ? "加载车架号中" : "请选择在库车架号"}
                options={frameOptions.map((item) => ({ value: item, label: item }))}
                mono
              />
            </Field>
          ) : null}
          {selectedProduct ? (
            <div className="rounded-[12px] border border-[#dce5f2] bg-[#f2f6fc] p-3 text-[11px] leading-5 text-[#52657f]">
              <div className="font-semibold text-[#344054]">
                {selectedProduct.brand} {selectedProduct.model_name}
              </div>
              <div>
                {[selectedProduct.vehicle_category, selectedProduct.vehicle_type, selectedProduct.battery_spec]
                  .filter(Boolean).join(" · ")}
              </div>
              <div>{warehouseName || "未选仓库"}可用车架号：{requiresFrame ? frameOptions.length : "无需车架号"}</div>
            </div>
          ) : null}
        </MobileSurface>
      ) : null}

      {step === 3 ? (
        <MobileSurface className="space-y-4 p-4">
          <MobileSectionHeading title="收款与上牌" meta={selectedProduct?.color || "标准款"} />
          <div className="grid grid-cols-2 gap-3">
            <MoneyField label="销售价" value={unitPrice} onChange={setUnitPrice} />
            <MoneyField label="本次实收" value={receivedAmount} onChange={setReceivedAmount} />
          </div>
          <Field label="收款账户">
            <MobileSelect
              value={accountId}
              onChange={setAccountId}
              placeholder={parsedReceivedAmount === 0 ? "未收款可不选" : "请选择收款账户"}
              options={accounts.map((item) => ({
                value: item.id,
                label: `${item.name} · ${item.account_type}`,
              }))}
            />
          </Field>
          {plateHandlingEnabled && requiresFrame ? (
            <Field label="上牌方式">
              <div className="grid grid-cols-2 gap-2">
                <ChoiceButton label="门店代办" active={plateHandling === "agency"} onClick={() => setPlateHandling("agency")} />
                <ChoiceButton label="客户自办" active={plateHandling === "self"} onClick={() => setPlateHandling("self")} />
              </div>
            </Field>
          ) : null}
          <div className="rounded-[12px] bg-[#f5f7fa] p-3 text-[11px] leading-5 text-[#667085]">
            实收小于售价时，系统会保留未收金额；实收大于 0 必须指定资金账户。
          </div>
        </MobileSurface>
      ) : null}

      {step === 4 ? (
        <MobileSurface className="overflow-hidden">
          <div className="border-b border-[#edf0f4] p-4">
            <MobileSectionHeading title="确认出库信息" meta="提交后扣减库存" />
          </div>
          <SummaryLine label="客户" value={customerName} />
          <SummaryLine label="车型" value={selectedVehicle?.label || "—"} />
          <SummaryLine label="颜色" value={selectedProduct?.color || "标准款"} />
          <SummaryLine label="车架号" value={requiresFrame ? frameNumber : "无需车架号"} mono />
          <SummaryLine label="出库仓库" value={warehouseName} />
          <SummaryLine label="销售价" value={parsedUnitPrice == null ? "—" : `¥${formatPrice(parsedUnitPrice)}`} />
          <SummaryLine label="本次实收" value={parsedReceivedAmount == null ? "—" : `¥${formatPrice(parsedReceivedAmount)}`} />
          <SummaryLine label="收款账户" value={selectedAccount?.name || (parsedReceivedAmount === 0 ? "未收款" : "—")} />
          {plateHandlingEnabled && requiresFrame ? (
            <SummaryLine label="上牌方式" value={plateHandling === "agency" ? "门店代办" : "客户自办"} />
          ) : null}
          <div className="m-4 flex gap-2 rounded-[12px] border border-[#ecd9b5] bg-[#fff9ed] p-3 text-[11px] leading-5 text-[#8a6428]">
            <MaterialSymbol name="warning" size={19} />
            <span>请核对车架号和收款账户。确认后会生成销售出库单并立即扣减库存。</span>
          </div>
        </MobileSurface>
      ) : null}

      <div className="sticky bottom-[calc(env(safe-area-inset-bottom)+72px)] z-10 -mx-4 flex gap-2 bg-gradient-to-t from-[#f7f8fb] via-[#f7f8fb] to-transparent px-4 pb-2 pt-6">
        {step > 1 ? (
          <MobileButton type="button" variant="secondary" className="flex-1" onClick={() => {
            setFormError(null);
            setStep((value) => value - 1);
          }}>
            上一步
          </MobileButton>
        ) : null}
        <MobileButton
          type="button"
          className={step > 1 ? "flex-[2]" : "w-full"}
          disabled={confirmMutation.isPending}
          onClick={step === 4 ? handleConfirm : goNext}
        >
          {confirmMutation.isPending ? (
            <MaterialSymbol name="progress_activity" size={19} className="animate-spin" />
          ) : (
            <MaterialSymbol name={step === 4 ? "local_shipping" : "arrow_forward"} size={19} />
          )}
          {confirmMutation.isPending ? "正在确认" : step === 4 ? "确认出库" : "下一步"}
        </MobileButton>
      </div>
    </div>
  );
}

function StepIndicator({ step }: { step: number }) {
  return (
    <div className="grid grid-cols-4 gap-1">
      {STEP_LABELS.map((label, index) => {
        const number = index + 1;
        const active = number === step;
        const done = number < step;
        return (
          <div key={label} className="text-center">
            <div className={cn("mx-auto grid h-7 w-7 place-items-center rounded-full text-[11px] font-semibold", active || done ? "bg-[#244f8f] text-white" : "bg-[#e9edf3] text-[#7a8394]")}>
              {done ? <MaterialSymbol name="check" size={15} /> : number}
            </div>
            <div className={cn("mt-1 text-[10px]", active ? "font-semibold text-[#244f8f]" : "text-[#7a8394]")}>{label}</div>
          </div>
        );
      })}
    </div>
  );
}

function StockOutSuccess({ detail, onNext }: { detail: StockOutOrderDetail; onNext: () => void }) {
  return (
    <div className="space-y-5 pt-8">
      <div className="text-center">
        <span className="mx-auto grid h-16 w-16 place-items-center rounded-full bg-[#eaf7f0] text-[#277354]">
          <MaterialSymbol name="check_circle" size={36} filled />
        </span>
        <h1 className="mt-5 text-[24px] font-semibold text-[#253147]">出库完成</h1>
        <p className="mt-2 text-[12px] text-[#667085]">库存已扣减，销售出库单已生成。</p>
      </div>
      <MobileSurface className="overflow-hidden">
        <SummaryLine label="出库单号" value={detail.order_no} mono />
        <SummaryLine label="客户" value={detail.customer_name || "—"} />
        <SummaryLine label="数量" value={`${detail.total_quantity} 台`} />
        <SummaryLine label="金额" value={`¥${formatPrice(detail.total_amount)}`} />
        <SummaryLine label="仓库" value={detail.warehouse_name} />
        <SummaryLine label="状态" value={detail.status} />
      </MobileSurface>
      <MobileButton type="button" className="w-full" onClick={onNext}>
        <MaterialSymbol name="add" size={19} />
        继续开单
      </MobileButton>
    </div>
  );
}

function RecentOrders({ query }: { query: ReturnType<typeof useStockOutOrders> }) {
  if (query.isLoading || query.isError || !query.data?.items.length) return null;
  return (
    <div className="space-y-2 border-t border-[#edf0f4] pt-4">
      <MobileSectionHeading title="最近出库" />
      {query.data.items.map((order) => (
        <div key={order.id} className="flex items-center gap-3 rounded-[12px] bg-[#f7f9fb] p-3">
          <MaterialSymbol name="receipt_long" size={20} className="text-[#50617b]" />
          <div className="min-w-0 flex-1">
            <div className="truncate text-[12px] font-semibold text-[#344054]">{order.customer_name || "未记录客户"}</div>
            <div className="mt-0.5 font-mono text-[10px] text-[#8a93a3]">{order.order_no}</div>
          </div>
          <MobileStatusPill tone="green">{order.status}</MobileStatusPill>
        </div>
      ))}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[11px] font-semibold text-[#667085]">{label}</span>
      {children}
    </label>
  );
}

function MobileSelect({
  value,
  options,
  placeholder,
  mono = false,
  onChange,
}: {
  value: string;
  options: Array<{ value: string; label: string }>;
  placeholder: string;
  mono?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <div className="relative">
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={cn(
          "h-11 w-full appearance-none rounded-[10px] border border-[#dfe4eb] bg-white px-3 pr-9 text-[14px] text-[#344054] outline-none focus:border-[#6f8fbf]",
          mono && "font-mono text-[12px]"
        )}
      >
        <option value="">{placeholder}</option>
        {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select>
      <MaterialSymbol name="expand_more" size={19} className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#8a93a3]" />
    </div>
  );
}

function MoneyField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Field label={label}>
      <div className="flex h-11 items-center rounded-[10px] border border-[#dfe4eb] bg-white px-3 focus-within:border-[#6f8fbf]">
        <span className="mr-1 text-[13px] text-[#7a8394]">¥</span>
        <input
          value={value}
          onChange={(event) => onChange(event.target.value)}
          inputMode="decimal"
          placeholder="0.00"
          className="min-w-0 flex-1 bg-transparent text-[14px] outline-none"
        />
      </div>
    </Field>
  );
}

function ChoiceButton({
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
        "h-11 rounded-[10px] border text-[13px] font-semibold",
        active ? "border-[#244f8f] bg-[#eef3fb] text-[#244f8f]" : "border-[#dfe4eb] bg-white text-[#667085]"
      )}
    >
      {label}
    </button>
  );
}

function SummaryLine({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="flex min-h-12 items-center justify-between gap-4 border-t border-[#edf0f4] px-4 first:border-t-0">
      <span className="text-[11px] text-[#7a8394]">{label}</span>
      <span className={cn("max-w-[260px] break-all text-right text-[12px] font-semibold text-[#344054]", mono && "font-mono")}>{value}</span>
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
