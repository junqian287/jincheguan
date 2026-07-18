"use client";

import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  FileText,
  Loader2,
  PackagePlus,
  Search,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { toast } from "sonner";
import {
  useConfirmNewPurchaseOrder,
  useCreatePurchaseOrderDraft,
  usePurchaseOrderMeta,
  usePurchaseOrders,
} from "@/features/procurement/purchase-order/hooks/usePurchaseOrders";
import type {
  PurchaseOrderFilters,
  PurchaseOrderProductOption,
  PurchaseOrderStatus,
  PurchaseOrderSummary,
} from "@/features/procurement/purchase-order/types/purchase-order";
import type { PurchaseOrderUpsertPayload } from "@/features/procurement/purchase-order/api/purchase-order";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn, formatPrice } from "@/shared/lib/utils";

const STATUS_OPTIONS: Array<"全部" | PurchaseOrderStatus> = ["全部", "草稿", "已下单", "已入库", "已作废"];
const DEFAULT_FILTERS: Partial<PurchaseOrderFilters> = {
  status: "全部",
  supplier_name: "全部",
  search: "",
  limit: 20,
};

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function toOrderedIso(value: string) {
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

function parseQuantity(value: string) {
  const num = Number(value);
  return Number.isInteger(num) && num > 0 ? num : null;
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusClass(status: PurchaseOrderStatus) {
  if (status === "已入库" || status === "已下单") return "bg-[#ecfdf3] text-[#067647]";
  if (status === "已作废") return "bg-[#fef2f2] text-[#b42318]";
  return "bg-[#fffaeb] text-[#b54708]";
}

export function MobilePurchaseOrdersPage() {
  const { user } = useAuth();
  const canManagePurchase = hasPermission(user, "purchase.manage");
  const currentHandlerName = user?.real_name?.trim() || user?.username?.trim() || "";

  const [filters, setFilters] = useState<Partial<PurchaseOrderFilters>>(DEFAULT_FILTERS);
  const [searchDraft, setSearchDraft] = useState("");
  const [orderedDate, setOrderedDate] = useState(todayString());
  const [supplierName, setSupplierName] = useState("");
  const [handlerName, setHandlerName] = useState(currentHandlerName);
  const [productSearch, setProductSearch] = useState("");
  const [skuId, setSkuId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [unitCost, setUnitCost] = useState("");
  const [remark, setRemark] = useState("");
  const [lastSaved, setLastSaved] = useState<PurchaseOrderSummary | null>(null);

  const metaQuery = usePurchaseOrderMeta(canManagePurchase);
  const ordersQuery = usePurchaseOrders(filters, canManagePurchase);
  const createDraftMutation = useCreatePurchaseOrderDraft();
  const confirmNewMutation = useConfirmNewPurchaseOrder();

  const productOptions = useMemo(
    () => metaQuery.data?.product_options ?? [],
    [metaQuery.data?.product_options]
  );
  const supplierOptions = metaQuery.data?.suppliers ?? [];
  const handlerOptions = metaQuery.data?.handlers ?? [];
  const selectedProduct = productOptions.find((item) => item.sku_id === skuId) ?? null;
  const rows = ordersQuery.data?.items ?? [];
  const filteredProductOptions = useMemo(() => {
    const keyword = productSearch.trim().toLowerCase();
    const options = keyword
      ? productOptions.filter((item) => item.label.toLowerCase().includes(keyword))
      : productOptions;
    return options.slice(0, 8);
  }, [productOptions, productSearch]);
  const parsedQuantity = parseQuantity(quantity);
  const parsedUnitCost = parseMoney(unitCost);
  const computedLineTotal =
    parsedQuantity && parsedUnitCost !== undefined ? parsedQuantity * parsedUnitCost : undefined;
  const isSaving = createDraftMutation.isPending || confirmNewMutation.isPending;

  useEffect(() => {
    if (!handlerName && currentHandlerName) {
      setHandlerName(currentHandlerName);
    }
  }, [currentHandlerName, handlerName]);

  function updateFilters(partial: Partial<PurchaseOrderFilters>) {
    setFilters((current) => ({ ...current, ...partial }));
  }

  function applySearch() {
    updateFilters({ search: searchDraft.trim() });
  }

  function resetFilters() {
    setFilters(DEFAULT_FILTERS);
    setSearchDraft("");
  }

  function selectProduct(option: PurchaseOrderProductOption) {
    setSkuId(option.sku_id);
    setProductSearch(option.label);
    setUnitCost(option.default_unit_cost ?? "");
  }

  function buildPayload(): PurchaseOrderUpsertPayload | null {
    if (!orderedDate) {
      toast.error("请选择下单日期");
      return null;
    }
    if (!supplierName.trim()) {
      toast.error("请填写供应商");
      return null;
    }
    if (!handlerName.trim()) {
      toast.error("请填写经办人");
      return null;
    }
    if (!selectedProduct) {
      toast.error("请选择订购车型和颜色");
      return null;
    }
    if (!parsedQuantity) {
      toast.error("请输入正确订购数量");
      return null;
    }
    if (unitCost.trim() && (parsedUnitCost === undefined || parsedUnitCost < 0)) {
      toast.error("进价格式不正确");
      return null;
    }

    return {
      ordered_at: toOrderedIso(orderedDate),
      supplier_name: supplierName.trim(),
      handler_name: handlerName.trim(),
      remark: remark.trim() || undefined,
      total_amount: computedLineTotal,
      items: [
        {
          sku_id: selectedProduct.sku_id,
          quantity: parsedQuantity,
          unit_cost: parsedUnitCost,
          line_total: computedLineTotal,
          remark: remark.trim() || undefined,
        },
      ],
    };
  }

  async function handleSaveDraft() {
    const payload = buildPayload();
    if (!payload) return;
    try {
      const detail = await createDraftMutation.mutateAsync(payload);
      setLastSaved(detail);
    } catch {
      // Mutation hook already displays the backend error.
    }
  }

  async function handleConfirm() {
    const payload = buildPayload();
    if (!payload) return;
    try {
      const detail = await confirmNewMutation.mutateAsync(payload);
      setLastSaved(detail);
      setSkuId("");
      setProductSearch("");
      setQuantity("1");
      setUnitCost("");
      setRemark("");
    } catch {
      // Mutation hook already displays the backend error.
    }
  }

  if (!canManagePurchase) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice title="暂无采购权限" text="请联系管理员开通采购管理权限后再使用手机端采购下单。" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">采购下单</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">现场补单、看草稿和跟踪近期采购</div>
        </div>
        <div className="rounded-full bg-[#eef2ff] p-2 text-[#3730a3]">
          <PackagePlus size={18} />
        </div>
      </header>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <SectionTitle title="快速下单" />

        <div className="grid grid-cols-2 gap-2">
          <MobileField label="下单日期">
            <input
              type="date"
              value={orderedDate}
              onChange={(event) => setOrderedDate(event.target.value)}
              className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
            />
          </MobileField>
          <MobileField label="经办人">
            <input
              value={handlerName}
              onChange={(event) => setHandlerName(event.target.value)}
              list="mobile-purchase-handlers"
              className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
              placeholder="经办人"
            />
            <datalist id="mobile-purchase-handlers">
              {handlerOptions.map((item) => (
                <option key={item} value={item} />
              ))}
            </datalist>
          </MobileField>
        </div>

        <MobileField label="供应商">
          <input
            value={supplierName}
            onChange={(event) => setSupplierName(event.target.value)}
            list="mobile-purchase-suppliers"
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
            placeholder={metaQuery.isLoading ? "加载供应商中" : "输入或选择供应商"}
          />
          <datalist id="mobile-purchase-suppliers">
            {supplierOptions.map((item) => (
              <option key={item} value={item} />
            ))}
          </datalist>
        </MobileField>

        <MobileField label="订购商品">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
            <input
              value={productSearch}
              onChange={(event) => {
                setProductSearch(event.target.value);
                setSkuId("");
              }}
              className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
              placeholder={metaQuery.isLoading ? "加载商品中" : "搜索车型、品牌、颜色"}
            />
          </div>
        </MobileField>

        {selectedProduct ? (
          <div className="rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] p-3">
            <div className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 text-[#16a34a]" />
              <div className="min-w-0">
                <div className="truncate text-[13px] font-semibold text-[#14532d]">{selectedProduct.label}</div>
                <div className="mt-1 text-[11px] text-[#166534]">
                  当前库存 {selectedProduct.current_stock} · 默认进价 ¥
                  {formatPrice(selectedProduct.default_unit_cost)}
                </div>
              </div>
            </div>
          </div>
        ) : filteredProductOptions.length > 0 ? (
          <div className="max-h-[220px] space-y-2 overflow-y-auto pr-1">
            {filteredProductOptions.map((option) => (
              <ProductOptionButton key={option.sku_id} option={option} onSelect={() => selectProduct(option)} />
            ))}
          </div>
        ) : (
          <Notice
            compact
            title="暂无商品可选"
            text={metaQuery.isLoading ? "商品数据同步中，请稍后。" : "换个关键词，或先在商品档案维护车型。"}
          />
        )}

        <div className="grid grid-cols-2 gap-2">
          <MobileField label="数量">
            <input
              inputMode="numeric"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
              className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
              placeholder="1"
            />
          </MobileField>
          <MobileField label="进价">
            <input
              inputMode="decimal"
              value={unitCost}
              onChange={(event) => setUnitCost(event.target.value)}
              className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
              placeholder="可不填"
            />
          </MobileField>
        </div>

        <MobileField label="备注">
          <textarea
            value={remark}
            onChange={(event) => setRemark(event.target.value)}
            className="min-h-[72px] w-full resize-none rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 py-2 text-[13px] outline-none focus:border-[#111827]"
            placeholder="可填写电池、颜色、到货约定等"
          />
        </MobileField>

        <div className="flex items-center justify-between rounded-xl bg-[#f8fafc] px-3 py-2 text-[12px]">
          <span className="text-[#64748b]">预估金额</span>
          <span className="font-semibold text-[#111827]">
            {computedLineTotal !== undefined ? `¥${formatPrice(computedLineTotal)}` : "未填写进价"}
          </span>
        </div>

        {lastSaved ? (
          <div className="rounded-xl border border-[#dbeafe] bg-[#eff6ff] px-3 py-2 text-[12px] text-[#1d4ed8]">
            最近处理：{lastSaved.order_no} · {lastSaved.status}
          </div>
        ) : null}

        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={handleSaveDraft}
            disabled={isSaving}
            className="h-11 rounded-xl border border-[#cbd5e1] bg-white text-[13px] font-semibold text-[#334155] disabled:opacity-60"
          >
            {createDraftMutation.isPending ? "保存中" : "存草稿"}
          </button>
          <button
            type="button"
            onClick={handleConfirm}
            disabled={isSaving}
            className="h-11 rounded-xl bg-[#111827] text-[13px] font-semibold text-white disabled:opacity-60"
          >
            {confirmNewMutation.isPending ? "确认中" : "确认下单"}
          </button>
        </div>
      </section>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <SectionTitle title="近期采购单" />
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
          <input
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") applySearch();
            }}
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
            placeholder="搜索单号、供应商、经办人"
          />
        </div>
        <div className="grid grid-cols-[1fr_auto] gap-2">
          <button
            type="button"
            onClick={applySearch}
            className="h-10 rounded-xl bg-[#111827] text-[13px] font-medium text-white"
          >
            搜索
          </button>
          <button
            type="button"
            onClick={resetFilters}
            className="h-10 rounded-xl border border-[#e5e7eb] px-3 text-[13px] font-medium text-[#475569]"
          >
            重置
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <MobileSelect
            label="状态"
            value={String(filters.status ?? "全部")}
            onChange={(value) => updateFilters({ status: value })}
            options={STATUS_OPTIONS.map((item) => ({ value: item, label: item }))}
          />
          <MobileSelect
            label="供应商"
            value={String(filters.supplier_name ?? "全部")}
            onChange={(value) => updateFilters({ supplier_name: value })}
            options={["全部", ...supplierOptions].map((item) => ({ value: item, label: item }))}
          />
        </div>
      </section>

      <section className="space-y-3 pb-2">
        {ordersQuery.isLoading ? (
          <div className="flex items-center justify-center rounded-xl border border-[#e5e7eb] bg-white py-8 text-[13px] text-[#64748b]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            同步采购单中
          </div>
        ) : ordersQuery.isError ? (
          <Notice title="采购单加载失败" text="请稍后重试，或检查当前账号的采购权限。" />
        ) : rows.length === 0 ? (
          <Notice title="暂无采购单" text="可以先用上方快速下单保存草稿或确认采购。" />
        ) : (
          rows.map((order) => <OrderCard key={order.id} order={order} />)
        )}
      </section>
    </div>
  );
}

function SectionTitle({ title }: { title: string }) {
  return (
    <div className="flex items-center gap-2 text-[14px] font-semibold text-[#111827]">
      <FileText size={15} />
      {title}
    </div>
  );
}

function MobileField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-[12px] font-medium text-[#475569]">{label}</span>
      {children}
    </label>
  );
}

function MobileSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
}) {
  return (
    <label className="block space-y-1.5">
      <span className="text-[12px] font-medium text-[#475569]">{label}</span>
      <span className="relative block">
        <select
          value={value}
          onChange={(event) => onChange(event.target.value)}
          className="h-10 w-full appearance-none rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 pr-9 text-[13px] text-[#111827] outline-none focus:border-[#111827]"
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
      </span>
    </label>
  );
}

function ProductOptionButton({
  option,
  onSelect,
}: {
  option: PurchaseOrderProductOption;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className="w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] p-3 text-left"
    >
      <div className="truncate text-[13px] font-semibold text-[#111827]">{option.label}</div>
      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-[#64748b]">
        <span>库存 {option.current_stock}</span>
        <span>默认进价 ¥{formatPrice(option.default_unit_cost)}</span>
      </div>
    </button>
  );
}

function OrderCard({ order }: { order: PurchaseOrderSummary }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="truncate text-[15px] font-semibold text-[#111827]">{order.order_no}</span>
            <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium", statusClass(order.status))}>
              {order.status}
            </span>
          </div>
          <div className="mt-1 truncate text-[12px] text-[#64748b]">
            {order.supplier_name || "未填写供应商"} · {order.handler_name || "未填写经办人"}
          </div>
        </div>
        <div className="text-right">
          <div className="text-[13px] font-semibold text-[#111827]">¥{formatPrice(order.total_amount)}</div>
          <div className="text-[11px] text-[#64748b]">金额</div>
        </div>
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2 text-center text-[12px]">
        <InfoCell label="车型" value={`${order.total_vehicle_types}`} />
        <InfoCell label="数量" value={`${order.total_quantity}`} />
        <InfoCell label="下单" value={formatDateTime(order.ordered_at)} />
      </div>
      {order.remark ? <div className="mt-3 rounded-lg bg-[#f8fafc] px-3 py-2 text-[12px] text-[#475569]">{order.remark}</div> : null}
    </article>
  );
}

function InfoCell({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f8fafc] px-2 py-2">
      <div className="truncate font-semibold text-[#111827]">{value}</div>
      <div className="mt-0.5 text-[11px] text-[#64748b]">{label}</div>
    </div>
  );
}

function Notice({ title, text, compact = false }: { title: string; text: string; compact?: boolean }) {
  return (
    <div
      className={cn(
        "rounded-xl border border-dashed border-[#cbd5e1] bg-white text-center",
        compact ? "px-3 py-4" : "px-5 py-8"
      )}
    >
      <AlertTriangle className="mx-auto h-5 w-5 text-[#94a3b8]" />
      <div className="mt-2 text-[13px] font-semibold text-[#111827]">{title}</div>
      <div className="mt-1 text-[12px] leading-5 text-[#64748b]">{text}</div>
    </div>
  );
}
