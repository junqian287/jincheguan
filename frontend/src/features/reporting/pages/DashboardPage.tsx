"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  Boxes,
  Loader2,
  PackageMinus,
  PackagePlus,
  Plus,
} from "lucide-react";
import {
  type DashboardOverview,
  type DashboardSalesTrendPoint,
  useDashboardOverview,
} from "@/features/reporting";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { cn, formatPrice } from "@/shared/lib/utils";

type TrendView = "monthly" | "weekly";
type HoveredBar = string | null;

function formatCurrency(value: number | string | null | undefined) {
  return `¥${formatPrice(value ?? 0)}`;
}

function formatCompactNumber(value: number) {
  const absolute = Math.abs(value);
  if (absolute >= 10000) {
    const compact = value / 10000;
    return `${Number.isInteger(compact) ? compact.toFixed(0) : compact.toFixed(1)}万`;
  }
  return formatPrice(value);
}

function formatSalesChange(value: number | null | undefined) {
  if (value == null) return "较昨日暂无可比";
  const normalized = Number(value);
  if (!Number.isFinite(normalized)) return "较昨日暂无可比";
  if (normalized === 0) return "较昨日持平";

  const direction = normalized > 0 ? "上升" : "下降";
  const percent = Math.abs(normalized).toLocaleString("zh-CN", {
    maximumFractionDigits: 1,
  });
  return `较昨日${direction} ${percent}%`;
}

function salesChangePillClass(value: number | null | undefined) {
  if (value == null || value === 0) return "pill";
  return value > 0 ? "pill pill-success" : "pill pill-warning";
}

function formatDateRange(start: string, end: string) {
  const s = new Date(start);
  const e = new Date(end);
  const f = (v: Date) =>
    `${v.getFullYear()}.${String(v.getMonth() + 1).padStart(2, "0")}.${String(v.getDate()).padStart(2, "0")}`;
  return `${f(s)} - ${f(e)}`;
}

function formatShortDate(value: string) {
  const d = new Date(value);
  return `${String(d.getMonth() + 1).padStart(2, "0")}/${String(d.getDate()).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function statusPill(status: string) {
  if (
    status === "已结清" ||
    status === "已完成" ||
    status === "已入库" ||
    status === "已出库"
  ) {
    return "pill pill-success";
  }
  if (status === "未结清" || status === "草稿") {
    return "pill pill-warning";
  }
  if (status === "已作废") {
    return "pill pill-danger";
  }
  return "pill";
}

function buildChartScale(points: DashboardSalesTrendPoint[]) {
  const maxValue = points.reduce((max, p) => Math.max(max, p.sold_quantity), 0);
  if (maxValue <= 0) {
    return {
      chartMax: 1,
      ticks: Array.from({ length: 5 }, (_, i) => 4 - i),
    };
  }
  const roughStep = maxValue / 4;
  const magnitude = 10 ** Math.max(0, Math.floor(Math.log10(roughStep)));
  const step = Math.ceil(roughStep / magnitude) * magnitude;
  const chartMax = step * 4;
  return {
    chartMax,
    ticks: Array.from({ length: 5 }, (_, i) => chartMax - step * i),
  };
}

function Eyebrow({ children }: { children: React.ReactNode }) {
  return (
    <div className="label-caps text-[var(--color-ink-subtle)]">
      {children}
    </div>
  );
}

function Section({
  title,
  description,
  actions,
  children,
}: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section>
      <header className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-2xl space-y-2">
          <h2 className="text-[22px] font-semibold tracking-[-0.01em] text-[var(--color-ink)]">
            {title}
          </h2>
          {description ? (
            <p className="text-[13px] leading-[1.65] text-[var(--color-ink-muted)] text-pretty">
              {description}
            </p>
          ) : null}
        </div>
        {actions ? (
          <div className="flex flex-wrap items-center gap-2">{actions}</div>
        ) : null}
      </header>
      {children}
    </section>
  );
}

function EmptyPanel({
  title,
  description,
  href,
  hrefLabel,
}: {
  title: string;
  description?: string;
  href?: string;
  hrefLabel?: string;
}) {
  return (
    <div className="flex min-h-[180px] flex-col items-center justify-center rounded-[10px] px-6 py-8 text-center shadow-[inset_0_0_0_1px_var(--color-hairline)] [background-image:radial-gradient(circle,var(--color-hairline-strong)_1px,transparent_1px)] [background-size:14px_14px]">
      <div className="text-[13px] font-medium text-[var(--color-ink)]">
        {title}
      </div>
      {description ? (
        <div className="mt-2 max-w-[320px] text-[12.5px] leading-[1.6] text-[var(--color-ink-muted)] text-balance">
          {description}
        </div>
      ) : null}
      {href && hrefLabel ? (
        <Link
          href={href}
          className="group mt-4 inline-flex items-center gap-1 text-[12px] font-medium text-[var(--color-ink)] transition hover:text-[var(--color-accent)]"
        >
          {hrefLabel}
          <ArrowRight className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5" />
        </Link>
      ) : null}
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="min-h-full bg-[var(--color-canvas)]">
      <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-10 px-6 py-10 lg:px-12">
        <div className="skeleton h-12 w-80" />
        <div className="skeleton h-56 rounded-[20px]" />
        <div className="grid gap-4 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="skeleton h-32 rounded-[10px]" />
          ))}
        </div>
        <div className="skeleton h-[420px] rounded-[10px]" />
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const [trendView, setTrendView] = useState<TrendView>("monthly");
  const [hoveredBar, setHoveredBar] = useState<HoveredBar>(null);
  const { data, isLoading, isError, refetch, isFetching } =
    useDashboardOverview();

  const activeTrend = useMemo(
    () =>
      trendView === "monthly"
        ? (data?.sales_monthly_trend ?? [])
        : (data?.sales_weekly_trend ?? []),
    [data?.sales_monthly_trend, data?.sales_weekly_trend, trendView]
  );
  const chart = useMemo(() => buildChartScale(activeTrend), [activeTrend]);

  useEffect(() => {
    return setAssistantPageContextOverride({
      resource_type: "dashboard",
      resource_id: null,
      filters: {
        dashboard_view: "经营总览",
        trend_view: trendView === "weekly" ? "week" : "month",
        period: "this_month",
      },
    });
  }, [trendView]);

  if (isLoading) return <DashboardSkeleton />;

  if (isError || !data) {
    return (
      <div className="flex h-full items-center justify-center bg-[var(--color-canvas)] px-6 py-16">
        <div className="card-editorial max-w-xl p-10 text-center">
          <Eyebrow>经营总览 · 加载失败</Eyebrow>
          <h1 className="mt-4 text-[28px] leading-tight tracking-[-0.015em] text-[var(--color-ink)]">
            加载失败
          </h1>
          <p className="mx-auto mt-3 max-w-sm text-[13px] leading-[1.65] text-[var(--color-ink-muted)] text-balance">
            首页读取真实经营数据。当前请求失败，优先检查后端接口与登录态。
          </p>
          <button
            type="button"
            onClick={() => void refetch()}
            className="btn-ink mt-8 mx-auto"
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
  isRefreshing,
}: {
  data: DashboardOverview;
  trendView: TrendView;
  onTrendViewChange: (value: TrendView) => void;
  hoveredBar: HoveredBar;
  onHoveredBarChange: (value: HoveredBar) => void;
  chartMax: number;
  ticks: number[];
  activeTrend: DashboardSalesTrendPoint[];
  isRefreshing: boolean;
}) {
  const quickActions = [
    { label: "新建车型", href: "/inventory/vehicles?action=new", icon: Plus },
    { label: "销售出库", href: "/stock-out", icon: PackageMinus },
    { label: "采购入库", href: "/stock-in", icon: PackagePlus },
    { label: "库存查看", href: "/stock", icon: Boxes },
  ];

  return (
    <div className="min-h-full bg-[var(--color-canvas)]">
      <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-12 px-6 pt-10 pb-14 lg:px-12 lg:pt-12">
        <header className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
          <div className="min-w-0 flex-1 space-y-4">
            <h1 className="text-[44px] leading-[1.05] tracking-[-0.01em] text-[var(--color-ink)]">
              经营总览
            </h1>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2 md:justify-end">
            <span className="pill shrink-0 whitespace-nowrap font-mono text-[11px] !px-3">
              <span className="text-[var(--color-ink-subtle)]">统计周期</span>
              <span className="whitespace-nowrap text-[var(--color-ink)]">
                {formatDateRange(
                  data.hero.current_period_start,
                  data.hero.current_period_end
                )}
              </span>
            </span>
            {isRefreshing ? (
              <span className="pill">
                <Loader2 className="h-3 w-3 animate-spin" />
                同步中
              </span>
            ) : null}
          </div>
        </header>

        <section className="card-editorial relative overflow-hidden grain">
          <div className="relative p-8 lg:p-12">
            <div className="space-y-6">
              <Eyebrow>本日营业额</Eyebrow>
              <div className="flex items-baseline gap-3">
                <span className="font-mono text-[64px] font-medium leading-none tracking-[-0.02em] tabular-nums text-[var(--color-ink)] lg:text-[80px]">
                  {formatCurrency(data.hero.today_sales_amount)}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-[13px]">
                <span className={salesChangePillClass(data.hero.today_sales_change_rate)}>
                  {formatSalesChange(data.hero.today_sales_change_rate)}
                </span>
              </div>
            </div>
          </div>
        </section>

        <section aria-label="快捷入口" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {quickActions.map((action) => {
            const Icon = action.icon;
            return (
              <Link
                key={action.label}
                href={action.href}
                className="group flex min-h-[104px] items-center justify-between rounded-[10px] bg-[var(--color-surface)] px-5 py-4 text-[var(--color-ink)] shadow-[inset_0_0_0_1px_var(--color-hairline)] transition hover:-translate-y-0.5 hover:shadow-[inset_0_0_0_1px_var(--color-hairline-strong),0_14px_28px_-20px_rgb(0_0_0_/_0.22)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-focus-line)]"
              >
                <span className="flex items-center gap-3">
                  <span className="flex h-10 w-10 items-center justify-center rounded-[8px] bg-[var(--color-surface-muted)] text-[var(--color-ink)] shadow-[inset_0_0_0_1px_var(--color-hairline)] transition group-hover:bg-[var(--color-ink)] group-hover:text-white">
                    <Icon className="h-5 w-5" />
                  </span>
                  <span className="text-[15px] font-semibold tracking-[-0.005em]">
                    {action.label}
                  </span>
                </span>
                <ArrowRight className="h-4 w-4 text-[var(--color-ink-faint)] transition group-hover:translate-x-0.5 group-hover:text-[var(--color-ink-muted)]" />
              </Link>
            );
          })}
        </section>

        <Section
          title={
            trendView === "monthly" ? "月度销量" : "本周销量"
          }
          actions={
            <>
              <div
                role="tablist"
                className="inline-flex rounded-[6px] bg-[var(--color-surface-muted)] p-0.5 shadow-[inset_0_0_0_1px_var(--color-hairline)]"
              >
                {(
                  [
                    { id: "monthly", label: "月度" },
                    { id: "weekly", label: "本周" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    role="tab"
                    aria-selected={trendView === opt.id}
                    onClick={() => {
                      onHoveredBarChange(null);
                      onTrendViewChange(opt.id);
                    }}
                    className={cn(
                      "h-7 rounded-[4px] px-3 text-[12px] font-medium transition",
                      trendView === opt.id
                        ? "bg-[var(--color-ink)] text-white shadow-[inset_0_1px_0_rgb(255_255_255_/_0.08)]"
                        : "text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
                    )}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
              <div className="pill">
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-[var(--color-accent)]" />
                  已出库数量
                </span>
              </div>
              {trendView === "weekly" ? (
                <div className="pill font-mono">{data.sales_week_period_label}</div>
              ) : null}
            </>
          }
        >
          <article className="card-flat overflow-hidden p-6 lg:p-8">
            {activeTrend.length === 0 ? (
              <EmptyPanel
                title="当前没有销售出库记录"
                href="/stock-out"
                hrefLabel="去销售出库"
              />
            ) : (
              <div className="overflow-x-auto">
                <div className="flex gap-5">
                  <div className="flex h-[260px] w-14 flex-none flex-col justify-between pb-[52px] text-right font-mono text-[10.5px] tabular-nums text-[var(--color-ink-subtle)]">
                    {ticks.map((t, i) => (
                      <span key={`${t}-${i}`}>{formatCompactNumber(t)}</span>
                    ))}
                  </div>

                  <div className="min-w-[820px] flex-1">
                    <div className="relative flex h-[208px] items-end gap-3 border-b border-[var(--color-hairline)]">
                      {ticks.slice(0, -1).map((t, i) => (
                        <div
                          key={`${t}-${i}`}
                          aria-hidden
                          className="pointer-events-none absolute left-0 right-0 border-t border-dashed border-[var(--color-hairline)]"
                          style={{
                            bottom: `${(i + 1) * (208 / (ticks.length - 1))}px`,
                          }}
                        />
                      ))}

                      {activeTrend.map((item, index) => {
                        const quantity = item.sold_quantity;
                        return (
                          <div
                            key={item.label}
                            className="relative z-10 flex min-w-[68px] flex-1 flex-col items-center gap-2"
                          >
                            <div className="flex h-[208px] items-end">
                              <QuantityBar
                                hovered={hoveredBar === item.label}
                                height={(quantity / chartMax) * 100}
                                delay={index * 45}
                                value={quantity}
                                onEnter={() => onHoveredBarChange(item.label)}
                                onLeave={() => {
                                  if (hoveredBar === item.label) {
                                    onHoveredBarChange(null);
                                  }
                                }}
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    <div className="mt-3 flex gap-3">
                      {activeTrend.map((item) => (
                        <div
                          key={item.label}
                          className="flex min-w-[68px] flex-1 flex-col items-center gap-0.5 font-mono text-[11px] tabular-nums"
                        >
                          <span className="text-[var(--color-ink-muted)]">
                            {item.label}
                          </span>
                          <span className="text-[var(--color-accent)]">
                            {formatCompactNumber(item.sold_quantity)} 台
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </article>
        </Section>

        <Section title="最近业务单据">
          <article className="card-flat overflow-hidden !p-0">
            {data.recent_documents.length === 0 ? (
              <div className="p-8">
                <EmptyPanel title="暂时还没有业务单据" />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[860px] border-separate border-spacing-0 text-[13px]">
                  <thead className="bg-[var(--color-surface-muted)]">
                    <tr>
                      {[
                        { label: "单号", align: "left" },
                        { label: "类型", align: "left" },
                        { label: "往来对象", align: "left" },
                        { label: "金额", align: "right" },
                        { label: "状态", align: "right" },
                        { label: "", align: "right" },
                      ].map((col, i) => (
                        <th
                          key={i}
                          className={cn(
                            "label-caps border-b border-[var(--color-hairline)] px-6 py-3",
                            col.align === "right" ? "text-right" : "text-left"
                          )}
                        >
                          {col.label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.recent_documents.map((doc) => (
                      <tr
                        key={doc.id}
                        className="group text-[var(--color-ink)] transition-colors hover:bg-[var(--color-surface-muted)]/60"
                      >
                        <td className="border-b border-[var(--color-hairline)] px-6 py-4 font-mono font-medium tabular-nums">
                          <Link
                            href={doc.href}
                            className="transition hover:text-[var(--color-accent)]"
                          >
                            {doc.document_no}
                          </Link>
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-6 py-4">
                          <div>{doc.document_type}</div>
                          <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[var(--color-ink-subtle)]">
                            {formatShortDate(doc.happened_at)}
                          </div>
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-6 py-4 text-[var(--color-ink-muted)]">
                          {doc.counterparty_name || (
                            <span className="text-[var(--color-ink-faint)]">
                              -
                            </span>
                          )}
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-6 py-4 text-right font-mono font-medium tabular-nums text-[var(--color-ink)]">
                          {formatCurrency(doc.amount)}
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-6 py-4 text-right">
                          <span className={statusPill(doc.status)}>
                            {doc.status}
                          </span>
                        </td>
                        <td className="border-b border-[var(--color-hairline)] px-6 py-4 text-right">
                          <Link
                            href={doc.href}
                            className="inline-flex h-7 w-7 items-center justify-center rounded-[6px] text-[var(--color-ink-faint)] opacity-0 transition-all duration-200 group-hover:bg-[var(--color-surface-muted)] group-hover:opacity-100 group-hover:text-[var(--color-ink)]"
                          >
                            <ArrowRight className="h-3.5 w-3.5" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </article>
        </Section>
      </div>

      <style jsx global>{`
        .chart-rise {
          animation: chart-rise 560ms cubic-bezier(0.2, 0.75, 0.25, 1) both;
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
    </div>
  );
}

function QuantityBar({
  hovered,
  height,
  delay,
  value,
  onEnter,
  onLeave,
}: {
  hovered: boolean;
  height: number;
  delay: number;
  value: number;
  onEnter: () => void;
  onLeave: () => void;
}) {
  return (
    <div className="relative flex h-full items-end">
      {hovered ? (
        <div className="pointer-events-none absolute -top-9 left-1/2 z-10 -translate-x-1/2 whitespace-nowrap rounded-[6px] bg-[var(--color-ink)] px-2.5 py-1 text-[11px] font-medium text-white shadow-md">
          <span className="text-[var(--color-ink-subtle)]">卖车</span>{" "}
          <span className="font-mono tabular-nums">
            {formatCompactNumber(value)} 台
          </span>
          <span
            aria-hidden
            className="absolute left-1/2 top-full -translate-x-1/2 border-4 border-transparent border-t-[var(--color-ink)]"
          />
        </div>
      ) : null}
      <div
        onMouseEnter={onEnter}
        onMouseLeave={onLeave}
        className={cn(
          "chart-rise cursor-pointer rounded-t-[2px] transition-all duration-200",
          "bg-[var(--color-accent)]",
          hovered
            ? "w-[14px] shadow-[0_0_0_3px_hsl(220_13%_72%_/_0.35)]"
            : "w-[10px] opacity-90 hover:opacity-100"
        )}
        style={{
          height: `${Math.max(0, height)}%`,
          animationDelay: `${delay}ms`,
        }}
      />
    </div>
  );
}
