"use client";

import { AlertTriangle, ChevronDown, FileText, Loader2, PackageMinus, Search } from "lucide-react";
import { useMemo, useState } from "react";
import {
  useSalesExchangeMeta,
  useSalesExchangeOrders,
} from "@/features/sales/sales-exchange/hooks/useSalesExchangeOrders";
import type {
  SalesExchangeFilters,
  SalesExchangeOrderStatus,
  SalesExchangeOrderSummary,
} from "@/features/sales/sales-exchange/types/sales-exchange";
import {
  useSalesReturnMeta,
  useSalesReturnOrders,
} from "@/features/sales/sales-return/hooks/useSalesReturnOrders";
import type {
  SalesReturnFilters,
  SalesReturnOrderStatus,
  SalesReturnOrderSummary,
} from "@/features/sales/sales-return/types/sales-return";
import {
  useStockOutMeta,
  useStockOutOrders,
} from "@/features/sales/stock-out/hooks/useStockOutOrders";
import type {
  StockOutFilters,
  StockOutOrderStatus,
  StockOutOrderSummary,
} from "@/features/sales/stock-out/types/stock-out";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn, formatPrice } from "@/shared/lib/utils";

const BUSINESS_TYPE = "批发" as const;

type WholesaleTab = "outbound" | "return" | "exchange";
type FilterPatch = Pick<Partial<StockOutFilters>, "status" | "customer_name" | "search">;

const STOCK_OUT_STATUS_OPTIONS: Array<"全部" | StockOutOrderStatus> = ["全部", "草稿", "已出库", "已作废"];
const RETURN_STATUS_OPTIONS: Array<"全部" | SalesReturnOrderStatus> = ["全部", "草稿", "已退货", "已作废"];
const EXCHANGE_STATUS_OPTIONS: Array<"全部" | SalesExchangeOrderStatus> = ["全部", "草稿", "已完成", "已作废"];

const DEFAULT_STOCK_OUT_FILTERS = {
  status: "全部",
  outbound_type: BUSINESS_TYPE,
  customer_name: "全部",
  search: "",
  limit: 20,
};
const DEFAULT_AFTER_SALES_FILTERS = {
  status: "全部",
  customer_name: "全部",
  search: "",
  limit: 20,
};

function formatDateTime(value: string | null | undefined) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusClass(status: string) {
  if (status === "已出库" || status === "已退货" || status === "已完成") {
    return "bg-[#ecfdf3] text-[#067647]";
  }
  if (status === "已作废") return "bg-[#fef2f2] text-[#b42318]";
  return "bg-[#fffaeb] text-[#b54708]";
}

export function MobileWholesalePage() {
  const { user } = useAuth();
  const canManageSales = hasPermission(user, "sales.manage");
  const [tab, setTab] = useState<WholesaleTab>("outbound");
  const [searchDraft, setSearchDraft] = useState("");
  const [stockOutFilters, setStockOutFilters] = useState<Partial<StockOutFilters>>(DEFAULT_STOCK_OUT_FILTERS);
  const [returnFilters, setReturnFilters] = useState<Partial<SalesReturnFilters>>(DEFAULT_AFTER_SALES_FILTERS);
  const [exchangeFilters, setExchangeFilters] = useState<Partial<SalesExchangeFilters>>(DEFAULT_AFTER_SALES_FILTERS);

  const stockOutMeta = useStockOutMeta(BUSINESS_TYPE, canManageSales);
  const stockOutOrders = useStockOutOrders(stockOutFilters, canManageSales);
  const returnMeta = useSalesReturnMeta(BUSINESS_TYPE, canManageSales);
  const returnOrders = useSalesReturnOrders(returnFilters, BUSINESS_TYPE, canManageSales);
  const exchangeMeta = useSalesExchangeMeta(BUSINESS_TYPE, canManageSales);
  const exchangeOrders = useSalesExchangeOrders(exchangeFilters, BUSINESS_TYPE, canManageSales);

  const customerOptions = useMemo(() => {
    if (tab === "outbound") return stockOutMeta.data?.customers ?? [];
    if (tab === "return") return returnMeta.data?.customers ?? [];
    return exchangeMeta.data?.customers ?? [];
  }, [exchangeMeta.data?.customers, returnMeta.data?.customers, stockOutMeta.data?.customers, tab]);

  const activeFilters = tab === "outbound" ? stockOutFilters : tab === "return" ? returnFilters : exchangeFilters;
  const statusOptions =
    tab === "outbound" ? STOCK_OUT_STATUS_OPTIONS : tab === "return" ? RETURN_STATUS_OPTIONS : EXCHANGE_STATUS_OPTIONS;
  const isLoading =
    tab === "outbound" ? stockOutOrders.isLoading : tab === "return" ? returnOrders.isLoading : exchangeOrders.isLoading;
  const isError =
    tab === "outbound" ? stockOutOrders.isError : tab === "return" ? returnOrders.isError : exchangeOrders.isError;
  const stockOutRows = stockOutOrders.data?.items ?? [];
  const returnRows = returnOrders.data?.items ?? [];
  const exchangeRows = exchangeOrders.data?.items ?? [];

  function updateActiveFilters(patch: FilterPatch) {
    if (tab === "outbound") {
      setStockOutFilters((current) => ({ ...current, ...patch, outbound_type: BUSINESS_TYPE }));
      return;
    }
    if (tab === "return") {
      setReturnFilters((current) => ({ ...current, ...patch }));
      return;
    }
    setExchangeFilters((current) => ({ ...current, ...patch }));
  }

  function applySearch() {
    updateActiveFilters({ search: searchDraft.trim() });
  }

  function resetFilters() {
    setSearchDraft("");
    if (tab === "outbound") {
      setStockOutFilters(DEFAULT_STOCK_OUT_FILTERS);
      return;
    }
    if (tab === "return") {
      setReturnFilters(DEFAULT_AFTER_SALES_FILTERS);
      return;
    }
    setExchangeFilters(DEFAULT_AFTER_SALES_FILTERS);
  }

  if (!canManageSales) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice title="暂无销售权限" text="请联系管理员开通销售管理权限后再查看批发业务。" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">批发业务</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">查看经销商批发出库、退货和换货</div>
        </div>
        <div className="rounded-full bg-[#eef2ff] p-2 text-[#3730a3]">
          <PackageMinus size={18} />
        </div>
      </header>

      <section className="grid grid-cols-3 rounded-xl border border-[#e5e7eb] bg-white p-1">
        <TabButton active={tab === "outbound"} label="出库" onClick={() => setTab("outbound")} />
        <TabButton active={tab === "return"} label="退货" onClick={() => setTab("return")} />
        <TabButton active={tab === "exchange"} label="换货" onClick={() => setTab("exchange")} />
      </section>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <SectionTitle title="筛选单据" />
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
          <input
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") applySearch();
            }}
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
            placeholder="搜索单号、经销商、经办人"
          />
        </div>
        <div className="grid grid-cols-[1fr_auto] gap-2">
          <button type="button" onClick={applySearch} className="h-10 rounded-xl bg-[#111827] text-[13px] font-medium text-white">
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
            value={String(activeFilters.status ?? "全部")}
            onChange={(value) => updateActiveFilters({ status: value })}
            options={statusOptions.map((item) => ({ value: item, label: item }))}
          />
          <MobileSelect
            label="经销商"
            value={String(activeFilters.customer_name ?? "全部")}
            onChange={(value) => updateActiveFilters({ customer_name: value })}
            options={["全部", ...customerOptions].map((item) => ({ value: item, label: item }))}
          />
        </div>
      </section>

      <section className="space-y-3 pb-2">
        {isLoading ? (
          <div className="flex items-center justify-center rounded-xl border border-[#e5e7eb] bg-white py-8 text-[13px] text-[#64748b]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            同步批发单据中
          </div>
        ) : isError ? (
          <Notice title="批发单据加载失败" text="请稍后重试，或检查当前账号的销售权限。" />
        ) : tab === "outbound" && stockOutRows.length === 0 ? (
          <Notice title="暂无批发出库" text="当前筛选条件下没有批发出库单。" />
        ) : tab === "return" && returnRows.length === 0 ? (
          <Notice title="暂无批发退货" text="当前筛选条件下没有批发退货单。" />
        ) : tab === "exchange" && exchangeRows.length === 0 ? (
          <Notice title="暂无批发换货" text="当前筛选条件下没有批发换货单。" />
        ) : tab === "outbound" ? (
          stockOutRows.map((order) => <OutboundCard key={order.id} order={order} />)
        ) : tab === "return" ? (
          returnRows.map((order) => <ReturnCard key={order.id} order={order} />)
        ) : (
          exchangeRows.map((order) => <ExchangeCard key={order.id} order={order} />)
        )}
      </section>
    </div>
  );
}

function TabButton({ active, label, onClick }: { active: boolean; label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn("h-10 rounded-lg text-[13px] font-semibold", active ? "bg-[#111827] text-white" : "text-[#475569]")}
    >
      {label}
    </button>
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

function OutboundCard({ order }: { order: StockOutOrderSummary }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <OrderCardHeader
        orderNo={order.order_no}
        status={order.status}
        counterparty={order.customer_name}
        handler={order.handler_name}
        amount={`¥${formatPrice(order.total_amount)}`}
      />
      <div className="mt-3 grid grid-cols-3 gap-2 text-center text-[12px]">
        <InfoCell label="车型" value={`${order.total_vehicle_types}`} />
        <InfoCell label="数量" value={`${order.total_quantity}`} />
        <InfoCell label="出库" value={formatDateTime(order.outbound_at)} />
      </div>
      <OrderMeta warehouse={order.warehouse_name} sourceNo={order.account_name} remark={order.remark} />
    </article>
  );
}

function ReturnCard({ order }: { order: SalesReturnOrderSummary }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <OrderCardHeader
        orderNo={order.order_no}
        status={order.status}
        counterparty={order.customer_name}
        handler={order.handler_name}
        amount={`¥${formatPrice(order.total_amount)}`}
      />
      <div className="mt-3 grid grid-cols-3 gap-2 text-center text-[12px]">
        <InfoCell label="车型" value={`${order.total_vehicle_types}`} />
        <InfoCell label="数量" value={`${order.total_quantity}`} />
        <InfoCell label="退货" value={formatDateTime(order.return_at)} />
      </div>
      <OrderMeta warehouse={order.warehouse_name} sourceNo={order.source_order_no ?? order.source_stock_out_order_no} remark={order.remark} />
    </article>
  );
}

function ExchangeCard({ order }: { order: SalesExchangeOrderSummary }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <OrderCardHeader
        orderNo={order.order_no}
        status={order.status}
        counterparty={order.customer_name}
        handler={order.handler_name}
        amount={`¥${formatPrice(order.total_difference_amount)}`}
      />
      <div className="mt-3 grid grid-cols-3 gap-2 text-center text-[12px]">
        <InfoCell label="明细" value={`${order.total_items}`} />
        <InfoCell label="数量" value={`${order.total_quantity}`} />
        <InfoCell label="换货" value={formatDateTime(order.exchange_at)} />
      </div>
      <OrderMeta warehouse={order.warehouse_name} sourceNo={order.source_stock_out_order_no} remark={order.remark} />
    </article>
  );
}

function OrderCardHeader({
  orderNo,
  status,
  counterparty,
  handler,
  amount,
}: {
  orderNo: string;
  status: string;
  counterparty: string | null;
  handler: string | null;
  amount: string;
}) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span className="truncate text-[15px] font-semibold text-[#111827]">{orderNo}</span>
          <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium", statusClass(status))}>
            {status}
          </span>
        </div>
        <div className="mt-1 truncate text-[12px] text-[#64748b]">
          {counterparty || "未填写经销商"} · {handler || "未填写经办人"}
        </div>
      </div>
      <div className="text-right">
        <div className="text-[13px] font-semibold text-[#111827]">{amount}</div>
        <div className="text-[11px] text-[#64748b]">金额</div>
      </div>
    </div>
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

function OrderMeta({
  warehouse,
  sourceNo,
  remark,
}: {
  warehouse: string;
  sourceNo: string | null;
  remark: string | null;
}) {
  return (
    <div className="mt-3 space-y-2 text-[12px] text-[#475569]">
      <div className="rounded-lg bg-[#f8fafc] px-3 py-2">
        仓库：{warehouse || "-"} · 关联：{sourceNo || "-"}
      </div>
      {remark ? <div className="rounded-lg bg-[#f8fafc] px-3 py-2">{remark}</div> : null}
    </div>
  );
}

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-[#cbd5e1] bg-white px-5 py-8 text-center">
      <AlertTriangle className="mx-auto h-5 w-5 text-[#94a3b8]" />
      <div className="mt-2 text-[13px] font-semibold text-[#111827]">{title}</div>
      <div className="mt-1 text-[12px] leading-5 text-[#64748b]">{text}</div>
    </div>
  );
}
