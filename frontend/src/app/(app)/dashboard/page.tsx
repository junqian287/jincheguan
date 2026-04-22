"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  AlertTriangle,
  BadgeDollarSign,
  Boxes,
  ChevronRight,
  ClipboardList,
  Loader2,
  PackageCheck,
  TrendingDown,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { useDashboardOverview } from "@/lib/hooks/useDashboard";
import { cn, formatPrice } from "@/lib/utils";
import type { DashboardOverview, DashboardTone, DashboardTrendPoint } from "@/types/dashboard";

type TrendView = "monthly" | "weekly";
type HoveredBar = { label: string; type: "income" | "expense" } | null;

function toNumber(value: number | string | null | undefined) {
  if (value == null) return 0;
  return typeof value === "number" ? value : Number.parseFloat(value);
}

function formatCurrency(value: number | string | null | undefined) {
  return `¥ ${formatPrice(value ?? 0)}`;
}

function formatCompactAmount(value: number) {
  const absolute = Math.abs(value);
  if (absolute >= 10000) {
    const compact = value / 10000;
    return `${Number.isInteger(compact) ? compact.toFixed(0) : compact.toFixed(1)}万`;
  }
  return formatPrice(value);
}

function formatDateRange(start: string, end: string) {
  const startDate = new Date(start);
  const endDate = new Date(end);
  const format = (value: Date) =>
    `${value.getFullYear()}.${String(value.getMonth() + 1).padStart(2, "0")}.${String(value.getDate()).padStart(2, "0")}`;
  return `${format(startDate)} - ${format(endDate)}`;
}

function formatShortDate(value: string) {
  const date = new Date(value);
  return `${String(date.getMonth() + 1).padStart(2, "0")}/${String(date.getDate()).padStart(2, "0")} ${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
}

function toneClasses(tone: DashboardTone) {
  if (tone === "green") return "bg-emerald-50 text-emerald-700";
  if (tone === "blue") return "bg-blue-50 text-blue-700";
  if (tone === "amber") return "bg-amber-50 text-amber-700";
  if (tone === "red") return "bg-rose-50 text-rose-700";
  return "bg-slate-100 text-slate-700";
}

function statusClasses(status: string) {
  if (status === "已结清" || status === "已完成" || status === "已入库" || status === "已出库") {
    return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  }
  if (status === "未结清" || status === "草稿") {
    return "bg-amber-50 text-amber-700 ring-amber-200";
  }
  if (status === "已作废") {
    return "bg-rose-50 text-rose-700 ring-rose-200";
  }
  return "bg-slate-100 text-slate-600 ring-slate-200";
}

function buildChartScale(points: DashboardTrendPoint[]) {
  const maxValue = points.reduce((max, point) => {
    return Math.max(max, toNumber(point.income), toNumber(point.expense));
  }, 0);
  if (maxValue <= 0) {
    return {
      chartMax: 1,
      ticks: Array.from({ length: 7 }, (_, index) => 6 - index),
    };
  }

  const roughStep = maxValue / 6;
  const magnitude = 10 ** Math.max(0, Math.floor(Math.log10(roughStep)));
  const step = Math.ceil(roughStep / magnitude) * magnitude;
  const chartMax = step * 6;
  return {
    chartMax,
    ticks: Array.from({ length: 7 }, (_, index) => chartMax - step * index),
  };
}

function DashboardSkeleton() {
  return (
    <div className="min-h-full bg-[#f7f8fa]">
      <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-6 px-6 py-6">
        <div className="h-64 animate-pulse rounded-[28px] bg-white/80" />
        <div className="h-[380px] animate-pulse rounded-[28px] bg-white/80" />
        <div className="grid gap-6 xl:grid-cols-3">
          <div className="h-64 animate-pulse rounded-[24px] bg-white/80" />
          <div className="h-64 animate-pulse rounded-[24px] bg-white/80" />
          <div className="h-64 animate-pulse rounded-[24px] bg-white/80" />
        </div>
        <div className="h-[320px] animate-pulse rounded-[28px] bg-white/80" />
      </div>
    </div>
  );
}

function EmptyPanel({
  title,
  description,
  href,
  hrefLabel,
}: {
  title: string;
  description: string;
  href?: string;
  hrefLabel?: string;
}) {
  return (
    <div className="flex min-h-[184px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/80 px-6 text-center">
      <div className="text-sm font-medium text-slate-800">{title}</div>
      <div className="mt-2 max-w-[260px] text-sm leading-6 text-slate-500">{description}</div>
      {href && hrefLabel ? (
        <Link
          href={href}
          className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-slate-700 transition hover:text-slate-900"
        >
          {hrefLabel}
          <ChevronRight className="h-4 w-4" />
        </Link>
      ) : null}
    </div>
  );
}

export default function DashboardPage() {
  const [trendView, setTrendView] = useState<TrendView>("monthly");
  const [hoveredBar, setHoveredBar] = useState<HoveredBar>(null);
  const { data, isLoading, isError, refetch, isFetching } = useDashboardOverview();

  const activeTrend = useMemo(
    () => (trendView === "monthly" ? data?.monthly_trend ?? [] : data?.weekly_trend ?? []),
    [data?.monthly_trend, data?.weekly_trend, trendView]
  );
  const chart = useMemo(() => buildChartScale(activeTrend), [activeTrend]);
  const activeNet = useMemo(
    () => activeTrend.reduce((sum, point) => sum + toNumber(point.net), 0),
    [activeTrend]
  );

  if (isLoading) return <DashboardSkeleton />;

  if (isError || !data) {
    return (
      <div className="flex h-full items-center justify-center bg-[#f7f8fa] px-6 py-10">
        <div className="w-full max-w-xl rounded-[28px] border border-slate-200 bg-white p-8 text-center shadow-[0_18px_60px_rgba(15,23,42,0.04)]">
          <div className="text-lg font-semibold text-slate-900">Dashboard 数据加载失败</div>
          <div className="mt-2 text-sm leading-6 text-slate-500">
            首页已经改成读取真实经营数据。当前请求失败，优先检查后端接口和登录态。
          </div>
          <button
            type="button"
            onClick={() => void refetch()}
            className="mt-6 inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-black"
          >
            {isFetching ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            重新加载
          </button>
        </div>
      </div>
    );
  }

  return (
    <DashboardContent
      data={data}
      trendView={trendView}
      onTrendViewChange={setTrendView}
      hoveredBar={hoveredBar}
      onHoveredBarChange={setHoveredBar}
      chartMax={chart.chartMax}
      ticks={chart.ticks}
      activeTrend={activeTrend}
      activeNet={activeNet}
      isRefreshing={isFetching}
    />
  );
}

function DashboardContent({
  data,
  trendView,
  onTrendViewChange,
  hoveredBar,
  onHoveredBarChange,
  chartMax,
  ticks,
  activeTrend,
  activeNet,
  isRefreshing,
}: {
  data: DashboardOverview;
  trendView: TrendView;
  onTrendViewChange: (value: TrendView) => void;
  hoveredBar: HoveredBar;
  onHoveredBarChange: (value: HoveredBar) => void;
  chartMax: number;
  ticks: number[];
  activeTrend: DashboardTrendPoint[];
  activeNet: number;
  isRefreshing: boolean;
}) {
  const heroChangeAmount = toNumber(data.hero.net_change_amount);
  const heroChangePositive = heroChangeAmount >= 0;
  const growthLabel =
    data.hero.net_change_rate == null
      ? "暂无可比上月数据"
      : `${heroChangePositive ? "+" : ""}${data.hero.net_change_rate.toFixed(1)}%`;
  const kpiCards = [
    {
      label: "当前库存总量",
      value: `${data.kpis.total_stock} 台`,
      detail: `低库存 ${data.kpis.low_stock_models} 个车型，缺货 ${data.kpis.out_of_stock_models} 个车型`,
      icon: Boxes,
      tone: "slate" as const,
    },
    {
      label: "库存货值",
      value: formatCurrency(data.kpis.inventory_value),
      detail: "按车型成本价估算当前库存货值",
      icon: PackageCheck,
      tone: "green" as const,
    },
    {
      label: "待处理单据",
      value: `${data.kpis.pending_documents} 笔`,
      detail: "草稿单据会集中显示在下方待处理面板",
      icon: ClipboardList,
      tone: "blue" as const,
    },
    {
      label: "未结清金额",
      value: formatCurrency(data.kpis.unsettled_amount),
      detail: `共 ${data.kpis.unsettled_record_count} 笔收支待跟进`,
      icon: BadgeDollarSign,
      tone: "amber" as const,
    },
  ];

  return (
    <div className="min-h-full bg-[#f7f8fa]">
      <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-6 px-6 py-6">
        <section className="overflow-hidden rounded-[28px] border border-white/70 bg-gradient-to-r from-[#fff6ed] via-white to-[#f8fafc] p-6 shadow-[0_18px_60px_rgba(15,23,42,0.06)]">
          <div className="flex flex-col gap-5 xl:flex-row xl:items-start xl:justify-between">
            <div className="space-y-3">
              <div className="inline-flex items-center rounded-full bg-[#fff0df] px-3 py-1 text-xs font-medium text-[#b45309]">
                本月经营净额
              </div>
              <div className="text-4xl font-semibold tracking-[-0.04em] text-slate-900">
                {formatCurrency(data.hero.month_net)}
              </div>
              <div className="flex flex-wrap items-center gap-3 text-sm text-slate-500">
                <span>
                  {heroChangePositive ? "较上月净增" : "较上月回落"} {formatCurrency(Math.abs(heroChangeAmount))}
                </span>
                <span
                  className={cn(
                    "inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-medium",
                    heroChangePositive
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-rose-50 text-rose-700"
                  )}
                >
                  {heroChangePositive ? (
                    <TrendingUp className="h-3.5 w-3.5" />
                  ) : (
                    <TrendingDown className="h-3.5 w-3.5" />
                  )}
                  {growthLabel}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <div className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600">
                {formatDateRange(data.hero.current_period_start, data.hero.current_period_end)}
              </div>
              {isRefreshing ? (
                <div className="inline-flex items-center gap-2 rounded-xl bg-white px-3 py-2 text-xs text-slate-500 shadow-sm">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  刷新中
                </div>
              ) : null}
            </div>
          </div>

          <div className="mt-6 grid gap-4 xl:grid-cols-4">
            {kpiCards.map((card) => {
              const Icon = card.icon;
              return (
                <article
                  key={card.label}
                  className={cn(
                    "rounded-[22px] border bg-white p-5 shadow-[0_8px_30px_rgba(15,23,42,0.03)]",
                    card.tone === "amber" ? "border-amber-200" : "border-slate-100"
                  )}
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="space-y-2">
                      <div className="text-sm font-medium text-slate-500">{card.label}</div>
                      <div className="text-[30px] font-semibold tracking-[-0.04em] text-slate-900">
                        {card.value}
                      </div>
                    </div>
                    <div className={cn("rounded-2xl p-3", toneClasses(card.tone))}>
                      <Icon className="h-5 w-5" />
                    </div>
                  </div>
                  <div
                    className={cn(
                      "mt-4 text-xs",
                      card.tone === "green"
                        ? "text-emerald-600"
                        : card.tone === "amber"
                          ? "text-amber-700"
                          : "text-slate-400"
                    )}
                  >
                    {card.detail}
                  </div>
                </article>
              );
            })}
          </div>
        </section>

        <section className="rounded-[28px] border border-slate-100 bg-white p-6 shadow-[0_18px_60px_rgba(15,23,42,0.04)]">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">
                {trendView === "monthly" ? "近 6 个月经营走势" : "近 7 天经营走势"}
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                {trendView === "monthly"
                  ? "直接对比收入和支出，判断本月净额是否建立在健康的收支结构上。"
                  : "按天观察经营收支节奏，快速看出本周哪几天出现大额收款或付款。"}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
              <div className="inline-flex rounded-xl bg-slate-100 p-1">
                <button
                  type="button"
                  onClick={() => {
                    onHoveredBarChange(null);
                    onTrendViewChange("monthly");
                  }}
                  className={cn(
                    "rounded-lg px-3 py-1.5 font-medium transition",
                    trendView === "monthly" ? "bg-slate-900 text-white" : "text-slate-500 hover:text-slate-700"
                  )}
                >
                  月度趋势
                </button>
                <button
                  type="button"
                  onClick={() => {
                    onHoveredBarChange(null);
                    onTrendViewChange("weekly");
                  }}
                  className={cn(
                    "rounded-lg px-3 py-1.5 font-medium transition",
                    trendView === "weekly" ? "bg-slate-900 text-white" : "text-slate-500 hover:text-slate-700"
                  )}
                >
                  本周趋势
                </button>
              </div>
              <div className="inline-flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
                收入
              </div>
              <div className="inline-flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-slate-900" />
                支出
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] font-medium text-slate-600">
                当前周期净额 {formatCurrency(activeNet)}
              </div>
            </div>
          </div>

          {activeTrend.length === 0 ? (
            <div className="mt-8">
              <EmptyPanel
                title="当前没有经营收支记录"
                description="先去经营收支里录入收入、支出或确认采购付款，Dashboard 才会形成真实趋势。"
                href="/finance"
                hrefLabel="去登记收支"
              />
            </div>
          ) : (
            <div className="mt-8">
              <div className="flex gap-4 overflow-x-auto pb-2">
                <div className="flex h-[280px] w-12 flex-none flex-col justify-between pb-[60px] text-right text-[11px] text-slate-400">
                  {ticks.map((tick, index) => (
                    <span key={`${tick}-${index}`}>{formatCompactAmount(tick)}</span>
                  ))}
                </div>

                <div className="min-w-[820px] flex-1">
                  <div className="relative flex h-[220px] items-end gap-3 border-b-2 border-slate-200">
                    {ticks.slice(0, -1).map((tick, index) => (
                      <div
                        key={`${tick}-${index}`}
                        className="pointer-events-none absolute left-0 right-0 border-t border-dashed border-slate-100"
                        style={{ bottom: `${(index + 1) * (220 / 6)}px` }}
                      />
                    ))}

                    {activeTrend.map((item, index) => {
                      const income = toNumber(item.income);
                      const expense = toNumber(item.expense);
                      return (
                        <div
                          key={item.label}
                          className="relative z-10 flex min-w-[68px] flex-1 flex-col items-center gap-3"
                        >
                          <div className="flex h-[220px] items-end gap-2">
                            <div className="relative flex h-full items-end">
                              {hoveredBar?.label === item.label && hoveredBar.type === "income" ? (
                                <div className="absolute -top-8 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-slate-900 px-2 py-1 text-[11px] font-medium text-white shadow-lg">
                                  收入 {formatCompactAmount(income)}
                                </div>
                              ) : null}
                              <div
                                onMouseEnter={() => onHoveredBarChange({ label: item.label, type: "income" })}
                                onMouseLeave={() => {
                                  if (hoveredBar?.label === item.label && hoveredBar.type === "income") {
                                    onHoveredBarChange(null);
                                  }
                                }}
                                className={cn(
                                  "chart-rise rounded-t-[6px] bg-emerald-500 transition-all duration-150",
                                  hoveredBar?.label === item.label && hoveredBar.type === "income"
                                    ? "w-4 shadow-[0_0_0_4px_rgba(16,185,129,0.14)]"
                                    : "w-3"
                                )}
                                style={{
                                  height: `${Math.max(0, (income / chartMax) * 100)}%`,
                                  animationDelay: `${index * 45}ms`,
                                }}
                              />
                            </div>
                            <div className="relative flex h-full items-end">
                              {hoveredBar?.label === item.label && hoveredBar.type === "expense" ? (
                                <div className="absolute -top-8 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-slate-900 px-2 py-1 text-[11px] font-medium text-white shadow-lg">
                                  支出 {formatCompactAmount(expense)}
                                </div>
                              ) : null}
                              <div
                                onMouseEnter={() => onHoveredBarChange({ label: item.label, type: "expense" })}
                                onMouseLeave={() => {
                                  if (hoveredBar?.label === item.label && hoveredBar.type === "expense") {
                                    onHoveredBarChange(null);
                                  }
                                }}
                                className={cn(
                                  "chart-rise rounded-t-[6px] bg-slate-900 transition-all duration-150",
                                  hoveredBar?.label === item.label && hoveredBar.type === "expense"
                                    ? "w-4 shadow-[0_0_0_4px_rgba(15,23,42,0.14)]"
                                    : "w-3"
                                )}
                                style={{
                                  height: `${Math.max(0, (expense / chartMax) * 100)}%`,
                                  animationDelay: `${index * 45 + 60}ms`,
                                }}
                              />
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  <div className="mt-4 flex gap-3">
                    {activeTrend.map((item) => (
                      <div key={item.label} className="flex min-w-[68px] flex-1 flex-col items-center gap-1 text-xs">
                        <span className="text-slate-500">{item.label}</span>
                        <span className="text-emerald-600">收 {formatCompactAmount(toNumber(item.income))}</span>
                        <span className="text-slate-600">支 {formatCompactAmount(toNumber(item.expense))}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}
        </section>

        <style jsx>{`
          .chart-rise {
            animation: chart-rise 480ms cubic-bezier(0.2, 0.75, 0.25, 1) both;
            transform-origin: bottom center;
          }

          @keyframes chart-rise {
            from {
              opacity: 0.35;
              transform: scaleY(0.001);
            }
            to {
              opacity: 1;
              transform: scaleY(1);
            }
          }
        `}</style>

        <section className="grid gap-6 xl:grid-cols-[1.1fr_1.1fr_1fr]">
          <article className="rounded-[24px] border border-slate-100 bg-white p-5 shadow-[0_12px_40px_rgba(15,23,42,0.04)]">
            <div className="flex items-center gap-2 text-slate-900">
              <ClipboardList className="h-5 w-5" />
              <h3 className="text-base font-semibold">今日待处理</h3>
            </div>
            <div className="mt-5 space-y-3">
              {data.todo_items.length === 0 ? (
                <EmptyPanel title="当前没有待处理事项" description="所有草稿单和未结清收支都已经处理完，这一块会自动恢复成空面板。" />
              ) : (
                data.todo_items.map((item) => (
                  <Link
                    key={item.key}
                    href={item.href}
                    className="flex items-center justify-between rounded-2xl bg-slate-50 px-4 py-3 text-sm text-slate-600 transition hover:bg-slate-100"
                  >
                    <div className="flex items-center gap-3">
                      <span className={cn("inline-flex rounded-full px-2 py-1 text-[11px] font-medium", toneClasses(item.tone))}>
                        {item.count}
                      </span>
                      <span>{item.label}</span>
                    </div>
                    <ChevronRight className="h-4 w-4 text-slate-400" />
                  </Link>
                ))
              )}
            </div>
          </article>

          <article className="rounded-[24px] border border-slate-100 bg-white p-5 shadow-[0_12px_40px_rgba(15,23,42,0.04)]">
            <div className="flex items-center gap-2 text-slate-900">
              <AlertTriangle className="h-5 w-5" />
              <h3 className="text-base font-semibold">库存风险 TOP</h3>
            </div>
            <div className="mt-5 space-y-5">
              {data.risk_items.length === 0 ? (
                <EmptyPanel
                  title="当前库存健康"
                  description="没有检测到低库存或缺货车型。后续这里会优先显示最需要补货的车型。"
                  href="/stock"
                  hrefLabel="查看库存"
                />
              ) : (
                data.risk_items.map((item) => (
                  <Link key={item.vehicle_id} href={item.href} className="block space-y-2 rounded-2xl px-1 py-1 transition hover:bg-slate-50">
                    <div className="flex items-center justify-between gap-4 text-sm">
                      <div className="min-w-0">
                        <div className="truncate text-slate-700">{item.brand} {item.vehicle_name}</div>
                        <div className="mt-1 text-xs text-slate-400">预警阈值 {item.stock_warning} 台</div>
                      </div>
                      <span className={cn("shrink-0 rounded-full px-2.5 py-1 text-xs font-medium", toneClasses(item.tone))}>
                        {item.status_label}
                      </span>
                    </div>
                    <div className="h-2.5 rounded-full bg-slate-100">
                      <div
                        className={cn(
                          "h-2.5 rounded-full",
                          item.tone === "red" ? "bg-rose-500" : "bg-amber-500"
                        )}
                        style={{ width: `${item.progress}%` }}
                      />
                    </div>
                  </Link>
                ))
              )}
            </div>
          </article>

          <article className="rounded-[24px] border border-slate-100 bg-white p-5 shadow-[0_12px_40px_rgba(15,23,42,0.04)]">
            <div className="flex items-center gap-2 text-slate-900">
              <Wallet className="h-5 w-5" />
              <h3 className="text-base font-semibold">经营提醒</h3>
            </div>
            <div className="mt-5 rounded-[22px] border border-slate-200 bg-slate-50 p-4">
              <div className="text-lg font-semibold text-slate-900">
                本月收入 {formatCurrency(data.hero.month_income)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                支出 {formatCurrency(data.hero.month_expense)}，净额 {formatCurrency(data.hero.month_net)}
              </div>
              <div className="mt-4 grid gap-2">
                <div className="flex items-center justify-between rounded-xl bg-white px-3 py-2 text-sm text-slate-600">
                  <span>待处理草稿单</span>
                  <span className="font-medium text-slate-900">{data.kpis.pending_documents} 笔</span>
                </div>
                <div className="flex items-center justify-between rounded-xl bg-white px-3 py-2 text-sm text-slate-600">
                  <span>未结清收支</span>
                  <span className="font-medium text-slate-900">{data.kpis.unsettled_record_count} 笔</span>
                </div>
                <div className="flex items-center justify-between rounded-xl bg-white px-3 py-2 text-sm text-slate-600">
                  <span>资料待补充</span>
                  <span className="font-medium text-slate-900">{data.kpis.missing_vehicle_profile_count} 个车型</span>
                </div>
              </div>
            </div>
            <div className="mt-4 flex items-center justify-between text-sm">
              <span className="text-slate-400">最近刷新 {formatShortDate(data.generated_at)}</span>
              <span className="font-medium text-amber-600">
                {data.kpis.low_stock_models + data.kpis.out_of_stock_models} 个车型存在补货压力
              </span>
            </div>
          </article>
        </section>

        <section className="rounded-[28px] border border-slate-100 bg-white p-6 shadow-[0_18px_60px_rgba(15,23,42,0.04)]">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">最近业务单据</h2>
              <p className="mt-1 text-sm text-slate-500">这里展示最近发生或最近更新的单据，方便继续追踪处理。</p>
            </div>
            <div className="flex flex-wrap gap-3">
              <Link
                href="/stock-in"
                className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
              >
                新建入库单
              </Link>
              <Link
                href="/stock-out"
                className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-black"
              >
                新建出库单
              </Link>
            </div>
          </div>

          {data.recent_documents.length === 0 ? (
            <div className="mt-6">
              <EmptyPanel
                title="暂时还没有业务单据"
                description="当你开始录入采购、出库、退换货或经营收支后，这里会自动汇总最近的业务流转。"
              />
            </div>
          ) : (
            <div className="mt-6 overflow-x-auto">
              <table className="w-full min-w-[860px] border-separate border-spacing-0 text-sm">
                <thead>
                  <tr className="text-left text-xs text-slate-400">
                    <th className="border-b border-slate-100 px-4 py-3 font-medium">单号</th>
                    <th className="border-b border-slate-100 px-4 py-3 font-medium">类型</th>
                    <th className="border-b border-slate-100 px-4 py-3 font-medium">往来对象</th>
                    <th className="border-b border-slate-100 px-4 py-3 text-right font-medium">金额</th>
                    <th className="border-b border-slate-100 px-4 py-3 text-right font-medium">状态</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent_documents.map((doc) => (
                    <tr key={doc.id} className="text-slate-700">
                      <td className="border-b border-slate-100 px-4 py-4 font-medium text-slate-900">
                        <Link href={doc.href} className="transition hover:text-slate-600">
                          {doc.document_no}
                        </Link>
                      </td>
                      <td className="border-b border-slate-100 px-4 py-4">
                        <div>{doc.document_type}</div>
                        <div className="mt-1 text-xs text-slate-400">{formatShortDate(doc.happened_at)}</div>
                      </td>
                      <td className="border-b border-slate-100 px-4 py-4">{doc.counterparty_name || "—"}</td>
                      <td className="border-b border-slate-100 px-4 py-4 text-right">
                        {formatCurrency(doc.amount)}
                      </td>
                      <td className="border-b border-slate-100 px-4 py-4 text-right">
                        <span className={cn("inline-flex rounded-full px-3 py-1 text-xs font-medium ring-1", statusClasses(doc.status))}>
                          {doc.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
