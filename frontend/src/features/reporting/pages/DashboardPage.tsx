"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  ClipboardList,
  Loader2,
  TrendingDown,
  TrendingUp,
  Wallet,
} from "lucide-react";
import {
  type DashboardOverview,
  type DashboardTone,
  type DashboardTrendPoint,
  useDashboardOverview,
} from "@/features/reporting";
import { cn, formatPrice } from "@/shared/lib/utils";

type TrendView = "monthly" | "weekly";
type HoveredBar = { label: string; type: "income" | "expense" } | null;

/* --------------------------------------------------------------
 *  Utilities
 * -------------------------------------------------------------- */
function toNumber(value: number | string | null | undefined) {
  if (value == null) return 0;
  return typeof value === "number" ? value : Number.parseFloat(value);
}

function formatCurrency(value: number | string | null | undefined) {
  return `¥${formatPrice(value ?? 0)}`;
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
  const s = new Date(start);
  const e = new Date(end);
  const f = (v: Date) =>
    `${v.getFullYear()}.${String(v.getMonth() + 1).padStart(2, "0")}.${String(v.getDate()).padStart(2, "0")}`;
  return `${f(s)} – ${f(e)}`;
}

function formatShortDate(value: string) {
  const d = new Date(value);
  return `${String(d.getMonth() + 1).padStart(2, "0")}/${String(d.getDate()).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function tonePill(tone: DashboardTone) {
  switch (tone) {
    case "green":
      return "pill pill-success";
    case "blue":
      return "pill";
    case "amber":
      return "pill pill-warning";
    case "red":
      return "pill pill-danger";
    default:
      return "pill";
  }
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

function buildChartScale(points: DashboardTrendPoint[]) {
  const maxValue = points.reduce(
    (max, p) => Math.max(max, toNumber(p.income), toNumber(p.expense)),
    0
  );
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

/* --------------------------------------------------------------
 *  Subcomponents
 * -------------------------------------------------------------- */

function Eyebrow({ children }: { children: React.ReactNode }) {
  return (
    <div className="label-caps flex items-center gap-3 text-[var(--color-ink-subtle)]">
      <span className="h-px w-6 bg-[var(--color-hairline-strong)]" />
      {children}
    </div>
  );
}

function Section({
  eyebrow,
  title,
  description,
  actions,
  children,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section>
      <header className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-2xl space-y-2">
          {eyebrow ? <Eyebrow>{eyebrow}</Eyebrow> : null}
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
  description: string;
  href?: string;
  hrefLabel?: string;
}) {
  return (
    <div className="flex min-h-[180px] flex-col items-center justify-center rounded-[10px] px-6 py-8 text-center shadow-[inset_0_0_0_1px_var(--color-hairline)] [background-image:radial-gradient(circle,var(--color-hairline-strong)_1px,transparent_1px)] [background-size:14px_14px]">
      <div className="text-[13px] font-medium text-[var(--color-ink)]">
        {title}
      </div>
      <div className="mt-2 max-w-[320px] text-[12.5px] leading-[1.6] text-[var(--color-ink-muted)] text-balance">
        {description}
      </div>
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
        <div className="grid gap-5 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="skeleton h-64 rounded-[10px]" />
          ))}
        </div>
      </div>
    </div>
  );
}

/* --------------------------------------------------------------
 *  Page
 * -------------------------------------------------------------- */

export default function DashboardPage() {
  const [trendView, setTrendView] = useState<TrendView>("monthly");
  const [hoveredBar, setHoveredBar] = useState<HoveredBar>(null);
  const { data, isLoading, isError, refetch, isFetching } =
    useDashboardOverview();

  const activeTrend = useMemo(
    () =>
      trendView === "monthly"
        ? (data?.monthly_trend ?? [])
        : (data?.weekly_trend ?? []),
    [data?.monthly_trend, data?.weekly_trend, trendView]
  );
  const chart = useMemo(() => buildChartScale(activeTrend), [activeTrend]);
  const activeNet = useMemo(
    () => activeTrend.reduce((sum, p) => sum + toNumber(p.net), 0),
    [activeTrend]
  );

  if (isLoading) return <DashboardSkeleton />;

  if (isError || !data) {
    return (
      <div className="flex h-full items-center justify-center bg-[var(--color-canvas)] px-6 py-16">
        <div className="card-editorial max-w-xl p-10 text-center">
          <Eyebrow>Dashboard · error</Eyebrow>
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
      label: "库存总量",
      unit: "台",
      value: `${data.kpis.total_stock}`,
      detail: `低库存 ${data.kpis.low_stock_models} · 缺货 ${data.kpis.out_of_stock_models}`,
      key: "I",
    },
    {
      label: "库存货值",
      unit: "",
      value: formatCurrency(data.kpis.inventory_value),
      detail: "按车型成本价估算",
      key: "V",
    },
    {
      label: "待处理单据",
      unit: "笔",
      value: `${data.kpis.pending_documents}`,
      detail: "草稿集中在待处理面板",
      key: "P",
    },
    {
      label: "未结清金额",
      unit: "",
      value: formatCurrency(data.kpis.unsettled_amount),
      detail: `${data.kpis.unsettled_record_count} 笔待跟进`,
      key: "D",
    },
  ];

  return (
    <div className="min-h-full bg-[var(--color-canvas)]">
      <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-14 px-6 pt-10 pb-14 lg:px-12 lg:pt-12">
        {/* —————————————————— Page Header —————————————————— */}
        <header className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
          <div className="space-y-4">
            <Eyebrow>
              <span className="dot-pulse text-[var(--color-accent)]" />
              Overview · live
            </Eyebrow>
            <h1 className="text-[48px] leading-[1.05] tracking-[-0.02em] text-[var(--color-ink)]">
              经营总览
            </h1>
            <p className="max-w-[560px] text-[13.5px] leading-[1.65] text-[var(--color-ink-muted)] text-pretty">
              实时汇总本月关键经营指标、库存健康度与待处理事项。所有数字基于真实业务单据与收支记录生成。
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="pill font-mono text-[11px] !px-3">
              <span className="text-[var(--color-ink-subtle)]">Period</span>
              <span className="text-[var(--color-ink)]">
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

        {/* —————————————————— Hero: Net Amount —————————————————— */}
        <section className="card-editorial relative overflow-hidden grain">
          <div className="relative grid gap-10 p-8 lg:grid-cols-[1.3fr_1fr] lg:p-12">
            <div className="space-y-6">
              <Eyebrow>本月经营净额 · Month Net</Eyebrow>
              <div className="flex items-baseline gap-3">
                <span className="font-mono text-[64px] font-medium leading-none tracking-[-0.02em] tabular-nums text-[var(--color-ink)] lg:text-[80px]">
                  {formatCurrency(data.hero.month_net)}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-[13px]">
                <span
                  className={cn(
                    "pill",
                    heroChangePositive ? "pill-success" : "pill-danger"
                  )}
                >
                  {heroChangePositive ? (
                    <TrendingUp className="h-3 w-3" />
                  ) : (
                    <TrendingDown className="h-3 w-3" />
                  )}
                  <span className="font-mono tabular-nums">{growthLabel}</span>
                </span>
                <span className="text-[var(--color-ink-muted)]">
                  {heroChangePositive ? "较上月净增" : "较上月回落"}{" "}
                  <span className="font-mono tabular-nums font-medium text-[var(--color-ink)]">
                    {formatCurrency(Math.abs(heroChangeAmount))}
                  </span>
                </span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-[1px] overflow-hidden rounded-[10px] bg-[var(--color-hairline)] shadow-[inset_0_0_0_1px_var(--color-hairline)]">
              <MiniMetric
                label="本月收入"
                value={formatCurrency(data.hero.month_income)}
                accent
              />
              <MiniMetric
                label="本月支出"
                value={formatCurrency(data.hero.month_expense)}
              />
              <MiniMetric
                label="上月净额"
                value={formatCurrency(data.hero.previous_month_net)}
              />
              <MiniMetric
                label="当前周期"
                value={formatCurrency(activeNet)}
                hint={trendView === "monthly" ? "近 6 个月" : "近 7 天"}
              />
            </div>
          </div>
        </section>

        {/* —————————————————— KPI Cards —————————————————— */}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {kpiCards.map((card) => (
            <article
              key={card.label}
              className="card-flat p-6 transition hover:shadow-[inset_0_0_0_1px_var(--color-hairline-strong)]"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 space-y-3">
                  <div className="label-caps">{card.label}</div>
                  <div className="flex items-baseline gap-1">
                    <span className="font-mono text-[30px] font-medium leading-none tracking-[-0.015em] tabular-nums text-[var(--color-ink)]">
                      {card.value}
                    </span>
                    {card.unit ? (
                      <span className="text-[12px] font-medium text-[var(--color-ink-subtle)]">
                        {card.unit}
                      </span>
                    ) : null}
                  </div>
                </div>
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-[6px] bg-[var(--color-surface-muted)] font-mono text-[11px] font-medium text-[var(--color-ink-subtle)] shadow-[inset_0_0_0_1px_var(--color-hairline)]">
                  {card.key}
                </span>
              </div>
              <div className="mt-5 text-[12px] leading-[1.5] text-[var(--color-ink-muted)]">
                {card.detail}
              </div>
            </article>
          ))}
        </div>

        {/* —————————————————— Trend Chart —————————————————— */}
        <Section
          eyebrow="Trend"
          title={
            trendView === "monthly" ? "近 6 个月经营走势" : "近 7 天经营走势"
          }
          description={
            trendView === "monthly"
              ? "直接对比收入和支出，判断本月净额是否建立在健康的收支结构上。"
              : "按天观察经营收支节奏，快速看出本周哪几天出现大额收款或付款。"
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
                  收入
                </span>
                <span className="mx-1 h-3 w-px bg-[var(--color-hairline)]" />
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-[var(--color-ink)]" />
                  支出
                </span>
              </div>
            </>
          }
        >
          <article className="card-flat overflow-hidden p-6 lg:p-8">
            {activeTrend.length === 0 ? (
              <EmptyPanel
                title="当前没有经营收支记录"
                description="先去经营收支里录入收入、支出或确认采购付款，Dashboard 才会形成真实趋势。"
                href="/finance"
                hrefLabel="去登记收支"
              />
            ) : (
              <div className="overflow-x-auto">
                <div className="flex gap-5">
                  <div className="flex h-[260px] w-14 flex-none flex-col justify-between pb-[52px] text-right font-mono text-[10.5px] tabular-nums text-[var(--color-ink-subtle)]">
                    {ticks.map((t, i) => (
                      <span key={`${t}-${i}`}>{formatCompactAmount(t)}</span>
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
                        const income = toNumber(item.income);
                        const expense = toNumber(item.expense);
                        return (
                          <div
                            key={item.label}
                            className="relative z-10 flex min-w-[68px] flex-1 flex-col items-center gap-2"
                          >
                            <div className="flex h-[208px] items-end gap-[6px]">
                              <BarPill
                                kind="income"
                                hovered={
                                  hoveredBar?.label === item.label &&
                                  hoveredBar.type === "income"
                                }
                                height={(income / chartMax) * 100}
                                delay={index * 45}
                                label={item.label}
                                value={income}
                                onEnter={() =>
                                  onHoveredBarChange({
                                    label: item.label,
                                    type: "income",
                                  })
                                }
                                onLeave={() => {
                                  if (
                                    hoveredBar?.label === item.label &&
                                    hoveredBar.type === "income"
                                  ) {
                                    onHoveredBarChange(null);
                                  }
                                }}
                              />
                              <BarPill
                                kind="expense"
                                hovered={
                                  hoveredBar?.label === item.label &&
                                  hoveredBar.type === "expense"
                                }
                                height={(expense / chartMax) * 100}
                                delay={index * 45 + 60}
                                label={item.label}
                                value={expense}
                                onEnter={() =>
                                  onHoveredBarChange({
                                    label: item.label,
                                    type: "expense",
                                  })
                                }
                                onLeave={() => {
                                  if (
                                    hoveredBar?.label === item.label &&
                                    hoveredBar.type === "expense"
                                  ) {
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
                            {formatCompactAmount(toNumber(item.income))}
                          </span>
                          <span className="text-[var(--color-ink)]">
                            {formatCompactAmount(toNumber(item.expense))}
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

        {/* —————————————————— Three Columns —————————————————— */}
        <div className="grid gap-5 xl:grid-cols-[1.1fr_1.1fr_1fr]">
          {/* Todo */}
          <article className="card-flat p-6">
            <header className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <span className="flex h-8 w-8 items-center justify-center rounded-[6px] bg-[var(--color-surface-muted)] text-[var(--color-ink)] shadow-[inset_0_0_0_1px_var(--color-hairline)]">
                  <ClipboardList className="h-3.5 w-3.5" />
                </span>
                <h3 className="text-[15px] font-semibold tracking-[-0.005em] text-[var(--color-ink)]">
                  今日待处理
                </h3>
              </div>
              <span className="pill font-mono">
                {data.todo_items.length}
              </span>
            </header>
            <div className="mt-5 space-y-1.5">
              {data.todo_items.length === 0 ? (
                <EmptyPanel
                  title="当前没有待处理事项"
                  description="所有草稿单和未结清收支都已经处理完，这一块会自动恢复成空面板。"
                />
              ) : (
                data.todo_items.map((item) => (
                  <Link
                    key={item.key}
                    href={item.href}
                    className="group flex items-center justify-between rounded-[6px] px-3 py-2.5 text-[13px] text-[var(--color-ink)] transition hover:bg-[var(--color-surface-muted)]"
                  >
                    <div className="flex items-center gap-3">
                      <span
                        className={cn(
                          "font-mono",
                          tonePill(item.tone),
                          "!min-w-[2rem] !justify-center"
                        )}
                      >
                        {item.count}
                      </span>
                      <span>{item.label}</span>
                    </div>
                    <ArrowRight className="h-3.5 w-3.5 text-[var(--color-ink-faint)] transition-all duration-200 group-hover:translate-x-0.5 group-hover:text-[var(--color-ink-muted)]" />
                  </Link>
                ))
              )}
            </div>
          </article>

          {/* Risk */}
          <article className="card-flat p-6">
            <header className="flex items-center gap-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-[6px] bg-[var(--color-danger-wash)] text-[var(--color-danger)] shadow-[inset_0_0_0_1px_hsl(2_70%_90%)]">
                <AlertTriangle className="h-3.5 w-3.5" />
              </span>
              <h3 className="text-[15px] font-semibold tracking-[-0.005em] text-[var(--color-ink)]">
                库存风险 TOP
              </h3>
            </header>
            <div className="mt-5 space-y-4">
              {data.risk_items.length === 0 ? (
                <EmptyPanel
                  title="当前库存健康"
                  description="没有检测到低库存或缺货车型。后续这里会优先显示最需要补货的车型。"
                  href="/stock"
                  hrefLabel="查看库存"
                />
              ) : (
                data.risk_items.map((item) => (
                  <Link
                    key={item.vehicle_id}
                    href={item.href}
                    className="group block space-y-2 rounded-[6px] px-2 py-2 transition hover:bg-[var(--color-surface-muted)]"
                  >
                    <div className="flex items-center justify-between gap-3 text-[13px]">
                      <div className="min-w-0">
                        <div className="truncate font-medium text-[var(--color-ink)]">
                          {item.brand} {item.vehicle_name}
                        </div>
                        <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[var(--color-ink-subtle)]">
                          预警阈值 {item.stock_warning} 台
                        </div>
                      </div>
                      <span className={cn(tonePill(item.tone), "shrink-0")}>
                        {item.status_label}
                      </span>
                    </div>
                    <div className="relative h-1 overflow-hidden rounded-full bg-[var(--color-surface-muted)] shadow-[inset_0_0_0_1px_var(--color-hairline)]">
                      <div
                        className={cn(
                          "absolute inset-y-0 left-0 transition-all duration-500",
                          item.tone === "red"
                            ? "bg-[var(--color-danger)]"
                            : "bg-[var(--color-warning)]"
                        )}
                        style={{ width: `${Math.max(item.progress, 2)}%` }}
                      />
                    </div>
                  </Link>
                ))
              )}
            </div>
          </article>

          {/* Financial brief */}
          <article className="card-flat p-6">
            <header className="flex items-center gap-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-[6px] bg-[var(--color-accent-wash)] text-[var(--color-accent-pressed)] shadow-[inset_0_0_0_1px_var(--color-accent-wash-strong)]">
                <Wallet className="h-3.5 w-3.5" />
              </span>
              <h3 className="text-[15px] font-semibold tracking-[-0.005em] text-[var(--color-ink)]">
                经营提醒
              </h3>
            </header>

            <div className="mt-5 rounded-[10px] bg-[var(--color-surface-muted)] p-4 shadow-[inset_0_0_0_1px_var(--color-hairline)]">
              <div className="label-caps">本月</div>
              <div className="mt-1.5 font-mono text-[24px] font-medium leading-none tracking-[-0.01em] tabular-nums text-[var(--color-ink)]">
                {formatCurrency(data.hero.month_income)}
              </div>
              <div className="mt-2 font-mono text-[11px] tabular-nums text-[var(--color-ink-subtle)]">
                支出 {formatCurrency(data.hero.month_expense)} · 净额{" "}
                {formatCurrency(data.hero.month_net)}
              </div>
            </div>

            <dl className="mt-4 space-y-0">
              <BriefRow
                label="待处理草稿单"
                value={`${data.kpis.pending_documents} 笔`}
              />
              <BriefRow
                label="未结清收支"
                value={`${data.kpis.unsettled_record_count} 笔`}
              />
              <BriefRow
                label="资料待补充"
                value={`${data.kpis.missing_vehicle_profile_count} 个车型`}
              />
            </dl>

            <div className="mt-5 flex items-center justify-between text-[11px]">
              <span className="text-[var(--color-ink-subtle)]">
                最近刷新{" "}
                <span className="font-mono tabular-nums text-[var(--color-ink-muted)]">
                  {formatShortDate(data.generated_at)}
                </span>
              </span>
              <span className="font-mono tabular-nums font-medium text-[var(--color-accent)]">
                {data.kpis.low_stock_models + data.kpis.out_of_stock_models}{" "}
                补货
              </span>
            </div>
          </article>
        </div>

        {/* —————————————————— Recent documents —————————————————— */}
        <Section
          eyebrow="Activity"
          title="最近业务单据"
          description="这里展示最近发生或最近更新的单据，方便继续追踪处理。"
          actions={
            <>
              <Link href="/stock-in" className="btn-outline">
                新建入库单
              </Link>
              <Link href="/stock-out" className="btn-ink">
                新建出库单
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </>
          }
        >
          <article className="card-flat overflow-hidden !p-0">
            {data.recent_documents.length === 0 ? (
              <div className="p-8">
                <EmptyPanel
                  title="暂时还没有业务单据"
                  description="当你开始录入采购、出库、退换货或经营收支后，这里会自动汇总最近的业务流转。"
                />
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
                              —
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

/* --------------------------------------------------------------
 *  Tiny cells
 * -------------------------------------------------------------- */

function MiniMetric({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: string;
  hint?: string;
  accent?: boolean;
}) {
  return (
    <div className="flex flex-col justify-between gap-3 bg-[var(--color-surface)] p-4">
      <div className="flex items-center justify-between">
        <span className="label-caps">{label}</span>
        {hint ? (
          <span className="font-mono text-[10px] tabular-nums text-[var(--color-ink-subtle)]">
            {hint}
          </span>
        ) : null}
      </div>
      <div
        className={cn(
          "font-mono text-[18px] font-medium leading-tight tracking-[-0.01em] tabular-nums",
          accent ? "text-[var(--color-accent)]" : "text-[var(--color-ink)]"
        )}
      >
        {value}
      </div>
    </div>
  );
}

function BriefRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-[var(--color-hairline)] py-3 text-[13px] text-[var(--color-ink-muted)] last:border-0">
      <span>{label}</span>
      <span className="font-mono tabular-nums font-medium text-[var(--color-ink)]">
        {value}
      </span>
    </div>
  );
}

function BarPill({
  kind,
  hovered,
  height,
  delay,
  value,
  onEnter,
  onLeave,
}: {
  kind: "income" | "expense";
  hovered: boolean;
  height: number;
  delay: number;
  label: string;
  value: number;
  onEnter: () => void;
  onLeave: () => void;
}) {
  const base =
    kind === "income"
      ? "bg-[var(--color-accent)]"
      : "bg-[var(--color-ink)]";
  const ringColor =
    kind === "income"
      ? "shadow-[0_0_0_3px_hsl(14_65%_52%_/_0.18)]"
      : "shadow-[0_0_0_3px_hsl(220_14%_10%_/_0.14)]";
  const tipLabel = kind === "income" ? "收入" : "支出";
  return (
    <div className="relative flex h-full items-end">
      {hovered ? (
        <div className="pointer-events-none absolute -top-9 left-1/2 z-10 -translate-x-1/2 whitespace-nowrap rounded-[6px] bg-[var(--color-ink)] px-2.5 py-1 text-[11px] font-medium text-white shadow-md">
          <span className="text-[var(--color-ink-subtle)]">{tipLabel}</span>{" "}
          <span className="font-mono tabular-nums">
            {formatCompactAmount(value)}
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
          "chart-rise rounded-t-[2px] transition-all duration-200 cursor-pointer",
          base,
          hovered ? cn("w-[12px]", ringColor) : "w-[9px] opacity-90 hover:opacity-100"
        )}
        style={{
          height: `${Math.max(0, height)}%`,
          animationDelay: `${delay}ms`,
        }}
      />
    </div>
  );
}
