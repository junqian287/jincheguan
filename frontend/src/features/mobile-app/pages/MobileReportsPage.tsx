"use client";

import Link from "next/link";
import { AlertTriangle, ArrowRight, Loader2, RefreshCcw } from "lucide-react";
import { useMemo, useState } from "react";
import {
  type DashboardRecentDocument,
  type DashboardRiskItem,
  type DashboardSalesTrendPoint,
  type DashboardTodoItem,
  type ProfitEventType,
  type ProfitFilters,
  type ProfitLine,
  useDashboardOverview,
  useProfitLines,
} from "@/features/reporting";
import { useAuth } from "@/shared/auth";
import { hasAnyPermission, hasPermission } from "@/shared/auth/permissions";
import { cn, formatPrice } from "@/shared/lib/utils";

type TrendView = "monthly" | "weekly";

const PROFIT_LINE_LIMIT = 8;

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

function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  });
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function eventLabel(value: ProfitEventType) {
  switch (value) {
    case "sale":
      return "销售";
    case "return":
      return "退货";
    case "exchange_return":
      return "换货退回";
    case "exchange_sale":
      return "换货卖出";
  }
}

function eventTone(value: ProfitEventType) {
  return value === "sale" || value === "exchange_sale" ? "success" : "warning";
}

function toMobileHref(href: string) {
  if (href.startsWith("/mobile-app")) return href;
  if (href.startsWith("/stock-in") || href.startsWith("/purchase-documents")) {
    return "/mobile-app/purchase/stock-in";
  }
  if (href.startsWith("/stock-out") || href.startsWith("/sales-documents")) {
    return "/mobile-app/sales/stock-out";
  }
  if (href.startsWith("/stock") || href.startsWith("/inventory")) {
    return "/mobile-app/inventory/stock";
  }
  if (href.startsWith("/finance")) return "/mobile-app/finance/records";
  if (href.startsWith("/profit") || href.startsWith("/dashboard")) return "/mobile-app/reports";
  return "/mobile-app";
}

export function MobileReportsPage() {
  const { user } = useAuth();
  const canViewReports = hasAnyPermission(user, ["finance.manage", "profit.view"]);
  const canViewDashboard = hasPermission(user, "finance.manage");
  const canViewProfit = hasPermission(user, "profit.view");
  const [trendView, setTrendView] = useState<TrendView>("monthly");

  const profitFilters = useMemo<ProfitFilters>(
    () => ({
      start_date: firstDayOfMonthString(),
      end_date: todayString(),
    }),
    []
  );
  const profitLineFilters = useMemo<ProfitFilters>(
    () => ({
      ...profitFilters,
      skip: 0,
      limit: PROFIT_LINE_LIMIT,
    }),
    [profitFilters]
  );

  const dashboardQuery = useDashboardOverview(canViewDashboard);
  const profitLinesQuery = useProfitLines(profitLineFilters, canViewProfit);

  const dashboard = dashboardQuery.data;
  const activeTrend = trendView === "monthly"
    ? (dashboard?.sales_monthly_trend ?? [])
    : (dashboard?.sales_weekly_trend ?? []);
  const profitLines = profitLinesQuery.data?.items ?? [];
  const isRefreshing = dashboardQuery.isFetching || profitLinesQuery.isFetching;

  function refresh() {
    if (canViewDashboard) void dashboardQuery.refetch();
    if (canViewProfit) {
      void profitLinesQuery.refetch();
    }
  }

  if (!canViewReports) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice
          title="暂无报表权限"
          text="请联系管理员开通经营收支或利润查看权限后再使用手机端报表。"
        />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">经营报表</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {dashboard?.generated_at ? `更新 ${formatDateTime(dashboard.generated_at)}` : "手机端经营看板"}
          </div>
        </div>
        <button
          type="button"
          onClick={refresh}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#e5e7eb] bg-white px-3 text-[12px] font-medium text-[#334155]"
        >
          {isRefreshing ? <Loader2 size={14} className="animate-spin" /> : <RefreshCcw size={14} />}
          刷新
        </button>
      </header>

      {canViewDashboard ? (
        <DashboardSection
          isLoading={dashboardQuery.isLoading}
          isError={dashboardQuery.isError}
          data={dashboard}
          trendView={trendView}
          activeTrend={activeTrend}
          onTrendViewChange={setTrendView}
        />
      ) : (
        <Notice
          title="经营总览未开放"
          text="经营总览需要经营收支权限；当前账号仍可查看已授权的利润报表。"
        />
      )}

      {canViewProfit ? (
        <ProfitSection
          isLoading={profitLinesQuery.isLoading}
          isError={profitLinesQuery.isError}
          lines={profitLines}
        />
      ) : (
        <Notice
          title="利润报表未开放"
          text="毛利、成本缺失和利润明细需要利润查看权限。"
        />
      )}
    </div>
  );
}

function DashboardSection({
  data,
  activeTrend,
  trendView,
  isLoading,
  isError,
  onTrendViewChange,
}: {
  data: ReturnType<typeof useDashboardOverview>["data"];
  activeTrend: DashboardSalesTrendPoint[];
  trendView: TrendView;
  isLoading: boolean;
  isError: boolean;
  onTrendViewChange: (value: TrendView) => void;
}) {
  if (isError) {
    return <Notice title="经营总览加载失败" text="请检查网络或稍后刷新。当前页面没有使用本地假数据。" danger />;
  }

  return (
    <section className="space-y-4">
      <section className="rounded-xl border border-[#e5e7eb] bg-white p-4">
        <SectionTitle title="销量趋势" right={data?.sales_week_period_label} />
        <div className="mt-3 grid grid-cols-2 rounded-xl border border-[#e5e7eb] bg-[#f8fafc] p-1">
          {([
            ["monthly", "月度"],
            ["weekly", "本周"],
          ] as const).map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => onTrendViewChange(value)}
              className={cn(
                "h-9 rounded-lg text-[13px] font-medium",
                trendView === value ? "bg-[#111827] text-white" : "text-[#475569]"
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <SalesTrendList points={activeTrend} loading={isLoading} />
      </section>

      <div className="grid gap-4">
        <DashboardList
          title="待办提醒"
          emptyText="暂无待办"
          items={data?.todo_items ?? []}
          renderItem={(item: DashboardTodoItem) => (
            <Link
              key={item.key}
              href={toMobileHref(item.href)}
              className="flex items-center justify-between rounded-xl border border-[#e5e7eb] bg-white px-3 py-3"
            >
              <div>
                <div className="text-[13px] font-medium text-[#111827]">{item.label}</div>
                <div className="mt-1 text-[12px] text-[#64748b]">{item.count} 条需要处理</div>
              </div>
              <ArrowRight size={16} className="text-[#94a3b8]" />
            </Link>
          )}
        />

        <DashboardList
          title="库存风险"
          emptyText="暂无库存风险"
          items={data?.risk_items ?? []}
          renderItem={(item: DashboardRiskItem) => <RiskCard key={item.vehicle_id} item={item} />}
        />

        <DashboardList
          title="最近单据"
          emptyText="暂无业务单据"
          items={data?.recent_documents ?? []}
          renderItem={(item: DashboardRecentDocument) => <RecentDocumentCard key={item.id} document={item} />}
        />
      </div>
    </section>
  );
}

function ProfitSection({
  lines,
  isLoading,
  isError,
}: {
  lines: ProfitLine[];
  isLoading: boolean;
  isError: boolean;
}) {
  if (isError) {
    return <Notice title="利润报表加载失败" text="利润接口请求失败，请刷新后再试。" danger />;
  }

  return (
    <section className="space-y-4">
      <div className="flex items-center justify-between px-1">
        <h2 className="text-[16px] font-semibold text-[#111827]">本月利润</h2>
        <span className="text-[12px] text-[#64748b]">按车架号成本计算</span>
      </div>

      <section className="rounded-xl border border-[#e5e7eb] bg-white p-4">
        <SectionTitle title="最近利润明细" right={isLoading ? "同步中" : `${lines.length} 条`} />
        <div className="mt-3 space-y-2">
          {lines.length === 0 ? (
            <EmptyState text={isLoading ? "利润明细同步中" : "本月暂无利润明细"} />
          ) : (
            lines.map((line) => <ProfitLineCard key={line.id} line={line} />)
          )}
        </div>
      </section>
    </section>
  );
}

function SalesTrendList({ points, loading }: { points: DashboardSalesTrendPoint[]; loading: boolean }) {
  const maxSold = Math.max(1, ...points.map((item) => item.sold_quantity));

  if (points.length === 0) {
    return <EmptyState text={loading ? "销量趋势同步中" : "暂无销量趋势"} />;
  }

  return (
    <div className="mt-4 space-y-2">
      {points.map((item) => {
        const width = `${Math.max(6, (item.sold_quantity / maxSold) * 100)}%`;
        return (
          <div key={`${item.label}-${item.period_start}`} className="space-y-1.5">
            <div className="flex items-center justify-between text-[12px]">
              <span className="font-medium text-[#334155]">{item.label}</span>
              <span className="font-mono text-[#111827]">{item.sold_quantity} 台</span>
            </div>
            <div className="h-2 rounded-full bg-[#e5e7eb]">
              <div className="h-2 rounded-full bg-[#111827]" style={{ width }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function DashboardList<T>({
  title,
  emptyText,
  items,
  renderItem,
}: {
  title: string;
  emptyText: string;
  items: T[];
  renderItem: (item: T) => React.ReactNode;
}) {
  return (
    <section className="space-y-2">
      <h2 className="px-1 text-[16px] font-semibold text-[#111827]">{title}</h2>
      <div className="space-y-2">
        {items.length === 0 ? <EmptyState text={emptyText} /> : items.map(renderItem)}
      </div>
    </section>
  );
}

function RiskCard({ item }: { item: DashboardRiskItem }) {
  const progress = `${Math.min(100, Math.max(0, item.progress))}%`;

  return (
    <Link
      href={toMobileHref(item.href)}
      className="block rounded-xl border border-[#e5e7eb] bg-white p-3"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-[13px] font-semibold text-[#111827]">{item.vehicle_name}</div>
          <div className="mt-1 text-[12px] text-[#64748b]">{item.brand || "未填品牌"}</div>
        </div>
        <Pill label={item.status_label} tone={item.tone === "red" ? "danger" : "neutral"} />
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2 text-[12px]">
        <SmallMetric label="当前库存" value={`${item.current_stock} 台`} />
        <SmallMetric label="预警线" value={`${item.stock_warning} 台`} />
      </div>
      <div className="mt-3 h-2 rounded-full bg-[#e5e7eb]">
        <div className="h-2 rounded-full bg-[#111827]" style={{ width: progress }} />
      </div>
    </Link>
  );
}

function RecentDocumentCard({ document }: { document: DashboardRecentDocument }) {
  return (
    <Link
      href={toMobileHref(document.href)}
      className="block rounded-xl border border-[#e5e7eb] bg-white p-3"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate font-mono text-[13px] font-semibold text-[#111827]">{document.document_no}</div>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {document.document_type} · {formatDate(document.happened_at)}
          </div>
        </div>
        <Pill label={document.status} tone={document.status.includes("作废") ? "danger" : "neutral"} />
      </div>
      <div className="mt-3 flex items-center justify-between text-[12px]">
        <span className="truncate text-[#64748b]">{document.counterparty_name || "未记录往来对象"}</span>
        <span className="font-mono font-semibold text-[#111827]">{formatCurrency(document.amount)}</span>
      </div>
    </Link>
  );
}

function ProfitLineCard({ line }: { line: ProfitLine }) {
  return (
    <div className="rounded-xl border border-[#e5e7eb] bg-[#f8fafc] p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate text-[13px] font-semibold text-[#111827]">{line.vehicle_name}</div>
          <div className="mt-1 truncate font-mono text-[11px] text-[#64748b]">{line.frame_number}</div>
        </div>
        <Pill label={eventLabel(line.event_type)} tone={eventTone(line.event_type)} />
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2">
        <SmallMetric label="销售额" value={formatCurrency(line.sale_amount)} />
        <SmallMetric label="成本" value={line.cost_status === "missing" ? "缺失" : formatCurrency(line.cost_amount)} />
        <SmallMetric label="毛利" value={formatCurrency(line.gross_profit)} />
      </div>
      <div className="mt-3 flex items-center justify-between text-[11px] text-[#64748b]">
        <span>{line.customer_name || "未记录客户"}</span>
        <span>{formatDate(line.event_at)}</span>
      </div>
    </div>
  );
}

function SmallMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f8fafc] px-2 py-2">
      <div className="text-[11px] text-[#64748b]">{label}</div>
      <div className="mt-1 break-words text-[12px] font-semibold text-[#111827]">{value}</div>
    </div>
  );
}

function SectionTitle({ title, right }: { title: string; right?: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <h2 className="text-[16px] font-semibold text-[#111827]">{title}</h2>
      {right ? <span className="text-[12px] text-[#64748b]">{right}</span> : null}
    </div>
  );
}

function Pill({ label, tone }: { label: string; tone: "neutral" | "success" | "warning" | "danger" }) {
  return (
    <span
      className={cn(
        "shrink-0 rounded-full px-2 py-1 text-[11px] font-medium",
        tone === "neutral" && "bg-[#f1f5f9] text-[#475569]",
        tone === "success" && "bg-[#dcfce7] text-[#166534]",
        tone === "warning" && "bg-[#fef3c7] text-[#92400e]",
        tone === "danger" && "bg-[#fee2e2] text-[#991b1b]"
      )}
    >
      {label}
    </span>
  );
}

function EmptyState({ text }: { text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-[#cbd5e1] bg-white px-4 py-6 text-center text-[13px] text-[#64748b]">
      {text}
    </div>
  );
}

function Notice({ title, text, danger = false }: { title: string; text: string; danger?: boolean }) {
  return (
    <div className={cn("rounded-xl border bg-white p-4 text-center", danger ? "border-[#fecaca]" : "border-[#e5e7eb]")}>
      <AlertTriangle size={22} className={cn("mx-auto", danger ? "text-[#dc2626]" : "text-[#64748b]")} />
      <div className="mt-2 text-[14px] font-semibold text-[#111827]">{title}</div>
      <div className="mx-auto mt-1 max-w-[280px] text-[12px] leading-5 text-[#64748b]">{text}</div>
    </div>
  );
}
