"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowDownUp,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Loader2,
  RefreshCcw,
  Search,
  TrendingUp,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import { type ProfitEventType, type ProfitFilters, useProfitLines, useProfitSummary } from "@/features/reporting";
import { cn, formatPrice } from "@/shared/lib/utils";

const PAGE_SIZE = 20;
const BUSINESS_TYPES: Array<NonNullable<ProfitFilters["business_type"]>> = ["全部", "零售", "批发"];
const EVENT_TYPES: Array<NonNullable<ProfitFilters["event_type"]>> = [
  "全部",
  "sale",
  "return",
  "exchange_return",
  "exchange_sale",
];

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function firstDayOfMonthString() {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10);
}

function formatCurrency(value: string | number | null | undefined) {
  return `¥${formatPrice(value ?? 0)}`;
}

function formatPercent(value: string | number | null | undefined) {
  if (value == null) return "—";
  const numeric = typeof value === "number" ? value : Number.parseFloat(value);
  if (!Number.isFinite(numeric)) return "—";
  return `${(numeric * 100).toFixed(1)}%`;
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function eventLabel(value: ProfitEventType | "全部") {
  switch (value) {
    case "sale":
      return "销售";
    case "return":
      return "退货";
    case "exchange_return":
      return "换货退回";
    case "exchange_sale":
      return "换货卖出";
    default:
      return "全部";
  }
}

function eventPillClass(value: ProfitEventType) {
  if (value === "sale" || value === "exchange_sale") return "pill pill-success";
  if (value === "return" || value === "exchange_return") return "pill pill-warning";
  return "pill";
}

function numeric(value: string | number | null | undefined) {
  if (value == null) return 0;
  return typeof value === "number" ? value : Number.parseFloat(value);
}

function amountClass(value: string | number | null | undefined) {
  const amount = numeric(value);
  if (amount > 0) return "text-emerald-700";
  if (amount < 0) return "text-red-700";
  return "text-[var(--color-ink)]";
}

function StatCard({
  label,
  value,
  detail,
  icon: Icon,
  tone = "default",
}: {
  label: string;
  value: string;
  detail?: string;
  icon: LucideIcon;
  tone?: "default" | "success" | "warning";
}) {
  return (
    <div className="card-editorial flex min-h-[128px] flex-col justify-between p-5">
      <div className="flex items-center justify-between gap-4">
        <span className="label-caps text-[var(--color-ink-muted)]">{label}</span>
        <span
          className={cn(
            "inline-flex h-9 w-9 items-center justify-center rounded-[8px]",
            tone === "success" && "bg-emerald-50 text-emerald-700",
            tone === "warning" && "bg-amber-50 text-amber-700",
            tone === "default" && "bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]"
          )}
        >
          <Icon className="h-4 w-4" />
        </span>
      </div>
      <div>
        <div className="text-[26px] font-semibold tracking-[-0.01em] text-[var(--color-ink)]">{value}</div>
        {detail ? <div className="mt-1 text-[12px] text-[var(--color-ink-muted)]">{detail}</div> : null}
      </div>
    </div>
  );
}

function ProfitSkeleton() {
  return (
    <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-6 px-6 py-8 lg:px-12">
      <div className="skeleton h-10 w-64" />
      <div className="grid gap-4 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, index) => (
          <div key={index} className="skeleton h-32 rounded-[10px]" />
        ))}
      </div>
      <div className="skeleton h-[520px] rounded-[10px]" />
    </div>
  );
}

export default function ProfitPage() {
  const [startDate, setStartDate] = useState(firstDayOfMonthString());
  const [endDate, setEndDate] = useState(todayString());
  const [businessType, setBusinessType] = useState<NonNullable<ProfitFilters["business_type"]>>("全部");
  const [eventType, setEventType] = useState<NonNullable<ProfitFilters["event_type"]>>("全部");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);

  const filters = useMemo<ProfitFilters>(
    () => ({
      start_date: startDate,
      end_date: endDate,
      business_type: businessType,
      event_type: eventType,
      search,
    }),
    [businessType, endDate, eventType, search, startDate]
  );
  const lineFilters = useMemo<ProfitFilters>(
    () => ({ ...filters, skip: page * PAGE_SIZE, limit: PAGE_SIZE }),
    [filters, page]
  );
  const summaryQuery = useProfitSummary(filters);
  const linesQuery = useProfitLines(lineFilters);
  const summary = summaryQuery.data;
  const lines = linesQuery.data?.items ?? [];
  const total = linesQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  function resetFilters() {
    setStartDate(firstDayOfMonthString());
    setEndDate(todayString());
    setBusinessType("全部");
    setEventType("全部");
    setSearch("");
    setPage(0);
  }

  if (summaryQuery.isLoading && linesQuery.isLoading) return <ProfitSkeleton />;

  return (
    <div className="min-h-full bg-[var(--color-canvas)]">
      <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-6 px-6 py-8 lg:px-12">
        <header className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="label-caps text-[var(--color-ink-subtle)]">经营利润</div>
            <h1 className="mt-2 text-[30px] font-semibold tracking-[-0.01em] text-[var(--color-ink)]">利润</h1>
          </div>
          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex h-10 items-center gap-2 rounded-[8px] border border-[var(--color-hairline)] px-4 text-[13px] font-medium text-[var(--color-ink)] transition hover:border-[var(--color-hairline-strong)] hover:bg-[var(--color-surface)]"
          >
            <RefreshCcw className="h-4 w-4" />
            重置
          </button>
        </header>

        <section className="grid gap-4 lg:grid-cols-5">
          <StatCard
            label="净销售额"
            value={formatCurrency(summary?.net_sales_amount)}
            detail={`${summary?.net_quantity ?? 0} 台净销量`}
            icon={Wallet}
          />
          <StatCard
            label="入库成本"
            value={formatCurrency(summary?.cost_amount)}
            detail="按车架号入库进价"
            icon={ArrowDownUp}
          />
          <StatCard
            label="毛利"
            value={formatCurrency(summary?.gross_profit)}
            detail={`毛利率 ${formatPercent(summary?.gross_margin)}`}
            icon={TrendingUp}
            tone="success"
          />
          <StatCard
            label="销售台数"
            value={`${summary?.sold_quantity ?? 0}`}
            detail={`退换 ${summary?.return_exchange_quantity ?? 0} 台`}
            icon={CalendarDays}
          />
          <StatCard
            label="成本缺失"
            value={`${summary?.cost_missing_count ?? 0}`}
            detail="未匹配入库进价"
            icon={AlertTriangle}
            tone={summary?.cost_missing_count ? "warning" : "default"}
          />
        </section>

        <section className="card-editorial overflow-hidden">
          <div className="border-b border-[var(--color-hairline)] p-5">
            <div className="grid gap-3 xl:grid-cols-[160px_160px_150px_170px_minmax(220px,1fr)]">
              <input
                type="date"
                value={startDate}
                onChange={(event) => {
                  setStartDate(event.target.value);
                  setPage(0);
                }}
                className="input-ink"
              />
              <input
                type="date"
                value={endDate}
                onChange={(event) => {
                  setEndDate(event.target.value);
                  setPage(0);
                }}
                className="input-ink"
              />
              <select
                value={businessType}
                onChange={(event) => {
                  setBusinessType(event.target.value as NonNullable<ProfitFilters["business_type"]>);
                  setPage(0);
                }}
                className="input-ink"
              >
                {BUSINESS_TYPES.map((item) => (
                  <option key={item} value={item}>
                    {item === "全部" ? "全部业务" : item}
                  </option>
                ))}
              </select>
              <select
                value={eventType}
                onChange={(event) => {
                  setEventType(event.target.value as NonNullable<ProfitFilters["event_type"]>);
                  setPage(0);
                }}
                className="input-ink"
              >
                {EVENT_TYPES.map((item) => (
                  <option key={item} value={item}>
                    {eventLabel(item)}
                  </option>
                ))}
              </select>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--color-ink-subtle)]" />
                <input
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value);
                    setPage(0);
                  }}
                  className="input-ink w-full pl-9"
                  placeholder="单号 / 车架号 / 车型 / 客户"
                />
              </div>
            </div>
          </div>

          {summaryQuery.isError || linesQuery.isError ? (
            <div className="flex min-h-[320px] items-center justify-center px-6 py-12 text-center">
              <div>
                <AlertTriangle className="mx-auto h-8 w-8 text-red-600" />
                <div className="mt-3 text-[14px] font-medium text-[var(--color-ink)]">利润数据加载失败</div>
              </div>
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[1280px] border-separate border-spacing-0 text-[13px]">
                  <thead>
                    <tr className="bg-[var(--color-surface-muted)] text-left text-[11px] uppercase tracking-[0.08em] text-[var(--color-ink-muted)]">
                      <th className="px-5 py-3 font-medium">日期</th>
                      <th className="px-5 py-3 font-medium">事件</th>
                      <th className="px-5 py-3 font-medium">单据</th>
                      <th className="px-5 py-3 font-medium">车辆</th>
                      <th className="px-5 py-3 font-medium">车架号</th>
                      <th className="px-5 py-3 text-right font-medium">销售额</th>
                      <th className="px-5 py-3 text-right font-medium">成本</th>
                      <th className="px-5 py-3 text-right font-medium">毛利</th>
                      <th className="px-5 py-3 text-right font-medium">毛利率</th>
                      <th className="px-5 py-3 font-medium">客户</th>
                      <th className="px-5 py-3 font-medium">入库单</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lines.map((line) => (
                      <tr key={line.id} className="border-b border-[var(--color-hairline)] align-top transition hover:bg-[var(--color-surface)]">
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4 text-[var(--color-ink-muted)]">
                          {formatDateTime(line.event_at)}
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4">
                          <span className={eventPillClass(line.event_type)}>{eventLabel(line.event_type)}</span>
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4">
                          <div className="font-mono text-[12px] text-[var(--color-ink)]">{line.source_order_no}</div>
                          {line.related_stock_out_order_no && line.related_stock_out_order_no !== line.source_order_no ? (
                            <div className="mt-1 font-mono text-[11px] text-[var(--color-ink-subtle)]">
                              原单 {line.related_stock_out_order_no}
                            </div>
                          ) : null}
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4">
                          <div className="font-medium text-[var(--color-ink)]">{line.vehicle_name}</div>
                          <div className="mt-1 text-[12px] text-[var(--color-ink-muted)]">
                            {[line.brand, line.sku_color].filter(Boolean).join(" · ") || "—"}
                          </div>
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4 font-mono text-[12px] text-[var(--color-ink)]">
                          {line.frame_number}
                        </td>
                        <td className={cn("border-b border-[var(--color-hairline)] px-5 py-4 text-right font-mono", amountClass(line.sale_amount))}>
                          {formatCurrency(line.sale_amount)}
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4 text-right">
                          <div className={cn("font-mono", amountClass(line.cost_amount))}>{formatCurrency(line.cost_amount)}</div>
                          {line.cost_status === "missing" ? (
                            <span className="pill pill-warning mt-1">成本缺失</span>
                          ) : null}
                        </td>
                        <td className={cn("border-b border-[var(--color-hairline)] px-5 py-4 text-right font-mono", amountClass(line.gross_profit))}>
                          {formatCurrency(line.gross_profit)}
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4 text-right font-mono text-[var(--color-ink-muted)]">
                          {formatPercent(line.gross_margin)}
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4 text-[var(--color-ink-muted)]">
                          {line.customer_name ?? "—"}
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-5 py-4">
                          <div className="font-mono text-[12px] text-[var(--color-ink-muted)]">{line.stock_in_order_no ?? "—"}</div>
                          <div className="mt-1 text-[11px] text-[var(--color-ink-subtle)]">{formatDateTime(line.inbound_at)}</div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {lines.length === 0 ? (
                <div className="flex min-h-[260px] items-center justify-center border-t border-[var(--color-hairline)] px-6 py-12 text-center">
                  <div className="text-[13px] text-[var(--color-ink-muted)]">暂无利润明细</div>
                </div>
              ) : null}

              <div className="flex flex-col gap-3 border-t border-[var(--color-hairline)] px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="text-[12px] text-[var(--color-ink-muted)]">
                  共 {total} 条 · 第 {Math.min(page + 1, totalPages)} / {totalPages} 页
                </div>
                <div className="flex items-center gap-2">
                  {linesQuery.isFetching ? <Loader2 className="h-4 w-4 animate-spin text-[var(--color-ink-muted)]" /> : null}
                  <button
                    type="button"
                    onClick={() => setPage((value) => Math.max(0, value - 1))}
                    disabled={page <= 0}
                    className="inline-flex h-9 items-center gap-1 rounded-[8px] border border-[var(--color-hairline)] px-3 text-[12px] font-medium text-[var(--color-ink)] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <ChevronLeft className="h-4 w-4" />
                    上一页
                  </button>
                  <button
                    type="button"
                    onClick={() => setPage((value) => Math.min(totalPages - 1, value + 1))}
                    disabled={page >= totalPages - 1}
                    className="inline-flex h-9 items-center gap-1 rounded-[8px] border border-[var(--color-hairline)] px-3 text-[12px] font-medium text-[var(--color-ink)] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    下一页
                    <ChevronRight className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
