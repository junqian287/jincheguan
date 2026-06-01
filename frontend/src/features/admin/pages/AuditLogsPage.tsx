"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowLeft, ChevronLeft, ChevronRight, FileSearch, Loader2, Search } from "lucide-react";
import { hasPermission, type AuditLog, useAuditLogs } from "@/features/admin";
import { useAuth } from "@/shared/auth";
import { PortalDropdown } from "@/shared/ui";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";

const PAGE_SIZE = 20;
const ACTION_OPTIONS = ["全部", "create", "update", "delete", "confirm", "pay", "adjust", "mark_inbound"];
const RESOURCE_TYPE_OPTIONS = [
  "全部",
  "vehicle",
  "counterparty",
  "account",
  "financial_record",
  "purchase_order",
  "purchase_return_order",
  "purchase_exchange_order",
  "stock_in_order",
  "stock_out_order",
  "sales_return_order",
  "sales_exchange_order",
  "user",
];

const ACTION_TONE: Record<string, "success" | "danger" | "accent" | "warning" | "neutral"> = {
  create: "success",
  delete: "danger",
  update: "accent",
  confirm: "success",
  void: "danger",
  pay: "warning",
  adjust: "warning",
  mark_inbound: "success",
};

function actionPillClass(action: string) {
  const tone = ACTION_TONE[action];
  switch (tone) {
    case "success":
      return "pill pill-success";
    case "danger":
      return "pill pill-danger";
    case "accent":
      return "pill pill-accent";
    case "warning":
      return "pill pill-warning";
    default:
      return "pill";
  }
}

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function firstDayOfMonthString() {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10);
}

function formatDateTime(value: string) {
  return new Date(value).toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export default function AuditLogsPage({
  embedded = false,
}: {
  embedded?: boolean;
} = {}) {
  const { user } = useAuth();
  const canView = hasPermission(user, "audit.view");
  const [filters, setFilters] = usePersistentPageState("audit-logs.filters", {
    action: "全部",
    resource_type: "全部",
    search: "",
    start_date: firstDayOfMonthString(),
    end_date: todayString(),
  });
  const [searchInput, setSearchInput] = usePersistentPageState("audit-logs.searchInput", "");
  const [page, setPage] = usePersistentPageState("audit-logs.page", 0);
  const [selectedLog, setSelectedLog] = useState<AuditLog | null>(null);

  const { data, isLoading } = useAuditLogs(
    {
      ...filters,
      skip: page * PAGE_SIZE,
      limit: PAGE_SIZE,
    },
    Boolean(canView)
  );

  const rows = data?.items;
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const stats = useMemo(
    () => ({
      total,
      actors: new Set((rows ?? []).map((item) => item.actor_user_id)).size,
      latestAt: rows?.[0]?.created_at ?? null,
    }),
    [rows, total]
  );

  useEffect(() => {
    if (!canView) return;
    return setAssistantPageContextOverride({
      resource_type: "audit_log",
      resource_id: selectedLog?.id ?? null,
      filters: {
        audit_log_id: selectedLog?.id ?? null,
        action: selectedLog?.action ?? filters.action,
        actor_name: selectedLog?.actor_name ?? null,
        audited_resource_type: selectedLog?.resource_type ?? filters.resource_type,
        audited_resource_id: selectedLog?.resource_id ?? null,
        resource_no: selectedLog?.resource_no ?? null,
        resource_name: selectedLog?.resource_name ?? null,
        summary: selectedLog?.summary ?? null,
        search: filters.search,
        start_date: filters.start_date,
        end_date: filters.end_date,
      },
    });
  }, [canView, filters, selectedLog]);

  function updateFilters(partial: Partial<typeof filters>) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  if (!canView) {
    return (
      <div
        className="flex h-full items-center justify-center px-8"
        style={{ backgroundColor: "var(--color-canvas)" }}
      >
        <div
          className="card-editorial px-10 py-12 text-center max-w-md"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="mx-auto mb-4 flex h-10 w-10 items-center justify-center"
            style={{
              borderRadius: "var(--radius-md)",
              backgroundColor: "var(--color-warning-wash)",
              color: "var(--color-warning)",
            }}
          >
            <FileSearch size={18} />
          </div>
          <h2 className="font-display text-[22px] tracking-tight" style={{ color: "var(--color-ink)" }}>
            无权限访问操作审计
          </h2>
          <p className="mt-2 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            当前角色没有查看操作审计日志的权限。
          </p>
        </div>
      </div>
    );
  }

  if (selectedLog) {
    return <AuditLogDetailPage log={selectedLog} onBack={() => setSelectedLog(null)} />;
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
        {/* Editorial header */}
        <header
          className={
            embedded
              ? "flex flex-col gap-4 px-6 pb-6 pt-8 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
              : "flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
          }
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <h1 className={embedded ? "text-[28px] font-medium tracking-tight" : "text-4xl tracking-tight"}>
              操作审计
            </h1>
          </div>
          {!embedded ? (
            <Link href="/settings" className="btn-outline">
              <ArrowLeft size={13} />
              返回设置
            </Link>
          ) : null}
        </header>

        <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
          <div className="space-y-6">
            {/* Stat strip */}
            <section className="grid gap-3 sm:grid-cols-3">
              <StatCard label="日志总数" value={String(stats.total)} />
              <StatCard label="当前页操作人" value={String(stats.actors)} />
              <StatCard
                label="最新操作"
                value={stats.latestAt ? formatDateTime(stats.latestAt) : "—"}
                mono
              />
            </section>

            {/* Filter bar */}
            <section className="card-flat p-5">
              <div className="grid gap-3 xl:grid-cols-[180px_200px_minmax(0,1fr)_160px_160px_auto]">
                <FilterField label="动作">
                  <PortalDropdown
                    value={filters.action}
                    onChange={(value) => updateFilters({ action: value })}
                    options={ACTION_OPTIONS.map((item) => ({ value: item, label: item }))}
                    className="h-9 rounded-md"
                  />
                </FilterField>
                <FilterField label="资源">
                  <PortalDropdown
                    value={filters.resource_type}
                    onChange={(value) => updateFilters({ resource_type: value })}
                    options={RESOURCE_TYPE_OPTIONS.map((item) => ({ value: item, label: item }))}
                    className="h-9 rounded-md"
                  />
                </FilterField>
                <FilterField label="搜索">
                  <div className="relative">
                    <Search
                      size={13}
                      className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                      style={{ color: "var(--color-ink-subtle)" }}
                    />
                    <input
                      value={searchInput}
                      onChange={(e) => setSearchInput(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && updateFilters({ search: searchInput.trim() })}
                      placeholder="操作人 / 单号 / 名称 / 摘要"
                      className="input-ink w-full pr-8"
                    />
                  </div>
                </FilterField>
                <FilterField label="开始日期">
                  <input
                    type="date"
                    value={filters.start_date}
                    onChange={(e) => updateFilters({ start_date: e.target.value })}
                    className="input-ink font-mono"
                  />
                </FilterField>
                <FilterField label="结束日期">
                  <input
                    type="date"
                    value={filters.end_date}
                    onChange={(e) => updateFilters({ end_date: e.target.value })}
                    className="input-ink font-mono"
                  />
                </FilterField>
                <div className="flex items-end gap-2">
                  <button
                    onClick={() => {
                      setSearchInput("");
                      setFilters({
                        action: "全部",
                        resource_type: "全部",
                        search: "",
                        start_date: firstDayOfMonthString(),
                        end_date: todayString(),
                      });
                      setPage(0);
                    }}
                    className="btn-outline"
                  >
                    重置
                  </button>
                  <button
                    onClick={() => updateFilters({ search: searchInput.trim() })}
                    className="btn-ink"
                  >
                    <Search size={13} />
                    查询
                  </button>
                </div>
              </div>
            </section>

            {/* Table */}
            <section className="card-flat overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[1180px] text-[13px]">
                  <thead>
                    <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                      <TH>时间</TH>
                      <TH>操作人</TH>
                      <TH>动作</TH>
                      <TH>资源类型</TH>
                      <TH>单号 / 名称</TH>
                      <TH>摘要</TH>
                      <TH align="right">详情</TH>
                    </tr>
                  </thead>
                  <tbody>
                    {isLoading ? (
                      <tr>
                        <td colSpan={7} className="px-4 py-20 text-center">
                          <Loader2
                            size={18}
                            className="mx-auto animate-spin"
                            style={{ color: "var(--color-ink-subtle)" }}
                          />
                        </td>
                      </tr>
                    ) : (rows ?? []).length === 0 ? (
                      <tr>
                        <td
                          colSpan={7}
                          className="px-4 py-20 text-center text-[13px]"
                          style={{ color: "var(--color-ink-subtle)" }}
                        >
                          暂无符合条件的审计记录
                        </td>
                      </tr>
                    ) : (
                      (rows ?? []).map((row) => (
                        <tr
                          key={row.id}
                          className="transition-colors"
                          style={{ borderTop: "1px solid var(--color-hairline)" }}
                          onMouseEnter={(e) => {
                            e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                          }}
                          onMouseLeave={(e) => {
                            e.currentTarget.style.backgroundColor = "";
                          }}
                        >
                          <TD muted mono>
                            {formatDateTime(row.created_at)}
                          </TD>
                          <TD>
                            <span style={{ fontWeight: 500 }}>{row.actor_name}</span>
                          </TD>
                          <TD>
                            <span className={actionPillClass(row.action)}>
                              <span className="font-mono">{row.action}</span>
                            </span>
                          </TD>
                          <TD muted mono>
                            {row.resource_type}
                          </TD>
                          <TD muted>{row.resource_no || row.resource_name || "—"}</TD>
                          <TD muted>
                            <span className="line-clamp-1">{row.summary || "—"}</span>
                          </TD>
                          <TD align="right">
                            <button
                              onClick={() => setSelectedLog(row)}
                              className="btn-ghost h-7 px-2 text-[12px]"
                            >
                              <FileSearch size={12} />
                              查看
                            </button>
                          </TD>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              <div
                className="flex items-center justify-between px-5 py-3 text-[12px]"
                style={{
                  borderTop: "1px solid var(--color-hairline)",
                  color: "var(--color-ink-muted)",
                }}
              >
                <div>
                  共 <span className="font-mono">{total}</span> 条
                  <span className="mx-1.5" style={{ color: "var(--color-ink-faint)" }}>
                    ·
                  </span>
                  第 <span className="font-mono">{page + 1}</span> /{" "}
                  <span className="font-mono">{totalPages}</span> 页
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((prev) => Math.max(prev - 1, 0))}
                    disabled={page === 0}
                    className="btn-outline h-7 px-3 text-[12px] disabled:opacity-40"
                  >
                    <ChevronLeft size={12} />
                    上一页
                  </button>
                  <button
                    onClick={() => setPage((prev) => Math.min(prev + 1, totalPages - 1))}
                    disabled={page >= totalPages - 1}
                    className="btn-outline h-7 px-3 text-[12px] disabled:opacity-40"
                  >
                    下一页
                    <ChevronRight size={12} />
                  </button>
                </div>
              </div>
            </section>
          </div>
        </div>
    </div>
  );
}

function FilterField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="label-caps">{label}</label>
      {children}
    </div>
  );
}

function TH({
  children,
  align = "left",
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
}) {
  return (
    <th
      className="px-4 py-3 text-[10px] font-medium uppercase tracking-[0.08em]"
      style={{
        textAlign: align,
        color: "var(--color-ink-subtle)",
        backgroundColor: "var(--color-surface-muted)",
      }}
    >
      {children}
    </th>
  );
}

function TD({
  children,
  align = "left",
  muted = false,
  mono = false,
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
  muted?: boolean;
  mono?: boolean;
}) {
  return (
    <td
      className={`px-4 py-3.5 ${mono ? "font-mono tabular-nums" : ""}`}
      style={{
        textAlign: align,
        color: muted ? "var(--color-ink-muted)" : "var(--color-ink)",
      }}
    >
      {children}
    </td>
  );
}

function StatCard({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="card-flat p-5">
      <span className="label-caps">{label}</span>
      <div
        className={`mt-3 font-display tracking-tight tabular-nums ${mono ? "font-mono" : ""}`}
        style={{
          color: "var(--color-ink)",
          fontSize: mono ? "18px" : "28px",
          lineHeight: 1.1,
        }}
      >
        {value}
      </div>
    </div>
  );
}

function AuditLogDetailPage({ log, onBack }: { log: AuditLog; onBack: () => void }) {
  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)] animate-fade-in">
      <header className="border-b border-[var(--color-hairline)] px-6 py-5 sm:px-10 lg:px-14">
        <button type="button" onClick={onBack} className="btn-ghost mb-4 h-8 px-2 text-[12px]">
          <ArrowLeft size={13} />
          返回操作审计
        </button>
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-md bg-[var(--color-accent-wash)] text-[var(--color-accent)]">
            <FileSearch size={18} />
          </div>
          <div>
            <h1 className="text-[28px] font-medium tracking-tight">{log.summary || "无摘要"}</h1>
            <p className="mt-1.5 font-mono text-[11px] text-[var(--color-ink-muted)]">
              ID {log.id}
            </p>
          </div>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-6 sm:px-10 lg:px-14">
        <section className="card-flat max-w-5xl overflow-hidden p-6">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <DetailField label="时间" value={formatDateTime(log.created_at)} mono />
            <DetailField label="操作人" value={log.actor_name} />
            <DetailField label="动作" value={log.action} mono />
            <DetailField label="资源类型" value={log.resource_type} mono />
            <DetailField label="资源编号" value={log.resource_no || "—"} mono />
            <DetailField label="资源名称" value={log.resource_name || "—"} />
            <DetailField label="资源 ID" value={log.resource_id || "—"} mono />
            <DetailField label="日志 ID" value={log.id} mono />
          </div>

          <div className="mt-6">
            <div className="mb-2 flex items-center justify-between">
              <span
                className="font-mono text-[10px] uppercase tracking-[0.1em]"
                style={{ color: "var(--color-ink-faint)" }}
              >
                read-only
              </span>
            </div>
            <pre
              className="max-h-[520px] overflow-auto p-5 font-mono text-[12px] leading-[1.7]"
              style={{
                borderRadius: "var(--radius-lg)",
                backgroundColor: "hsl(222 20% 8%)",
                color: "hsl(220 14% 88%)",
                border: "1px solid hsl(222 18% 14%)",
              }}
            >
              {JSON.stringify(log.detail ?? {}, null, 2)}
            </pre>
          </div>
        </section>
      </div>
    </div>
  );
}

function DetailField({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div
      className="px-4 py-3"
      style={{
        borderRadius: "var(--radius-md)",
        border: "1px solid var(--color-hairline)",
        backgroundColor: "var(--color-surface-muted)",
      }}
    >
      <div className="label-caps">{label}</div>
      <div
        className={`mt-1.5 break-all text-[13px] ${mono ? "font-mono" : ""}`}
        style={{ color: "var(--color-ink)" }}
      >
        {value}
      </div>
    </div>
  );
}
