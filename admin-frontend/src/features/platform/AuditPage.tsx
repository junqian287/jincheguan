"use client";

import { useMemo, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, Loader2, Search } from "lucide-react";
import { PortalDropdown } from "@/shared/ui";
import { usePlatformAuditLogs } from "@/features/platform/usePlatformAuditLogs";
import type { AuditLog } from "@/features/platform/auditTypes";

const PAGE_SIZE = 20;
const ACTION_OPTIONS = ["全部", "create", "update", "update_assistant_key", "reset_admin_password"];
const RESOURCE_TYPE_OPTIONS = ["全部", "platform_company", "platform_company_assistant_key"];

const ACTION_LABELS: Record<string, string> = {
  create: "创建",
  update: "更新",
  update_assistant_key: "更新 Key",
  reset_admin_password: "重置密码",
};

const RESOURCE_LABELS: Record<string, string> = {
  platform_company: "客户公司",
  platform_company_assistant_key: "Agent Key",
};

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

function actionPillClass(action: string) {
  if (action === "create") return "pill pill-success";
  if (action === "reset_admin_password") return "pill pill-warning";
  return "pill pill-accent";
}

export function AuditPage() {
  const [filters, setFilters] = useState({
    action: "全部",
    resource_type: "全部",
    search: "",
    start_date: firstDayOfMonthString(),
    end_date: todayString(),
  });
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);
  const [selectedLog, setSelectedLog] = useState<AuditLog | null>(null);

  const { data, isLoading } = usePlatformAuditLogs({
    ...filters,
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE,
  });
  const rows = useMemo(() => data?.items ?? [], [data]);
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const stats = useMemo(
    () => ({
      total,
      actors: new Set(rows.map((item) => item.actor_user_id)).size,
      latestAt: rows[0]?.created_at ?? null,
    }),
    [rows, total]
  );

  function updateFilters(partial: Partial<typeof filters>) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  if (selectedLog) {
    return <AuditLogDetailPage log={selectedLog} onBack={() => setSelectedLog(null)} />;
  }

  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)]">
      <header className="flex flex-col gap-4 border-b border-[var(--color-hairline)] px-6 pb-6 pt-8 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14">
        <div>
          <p className="label-caps mb-2">Platform</p>
          <h1 className="text-4xl tracking-tight">平台审计</h1>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="grid gap-3 sm:grid-cols-3">
            <StatCard label="日志总数" value={String(stats.total)} />
            <StatCard label="当前页操作人" value={String(stats.actors)} />
            <StatCard
              label="最新操作"
              value={stats.latestAt ? formatDateTime(stats.latestAt) : "-"}
              mono
            />
          </section>

          <section className="card-flat p-5">
            <div className="grid gap-3 xl:grid-cols-[180px_220px_minmax(0,1fr)_160px_160px_auto]">
              <FilterField label="动作">
                <PortalDropdown
                  value={filters.action}
                  onChange={(value) => updateFilters({ action: value })}
                  options={ACTION_OPTIONS.map((item) => ({
                    value: item,
                    label: item === "全部" ? item : ACTION_LABELS[item] ?? item,
                  }))}
                  className="h-9 rounded-md"
                />
              </FilterField>
              <FilterField label="资源">
                <PortalDropdown
                  value={filters.resource_type}
                  onChange={(value) => updateFilters({ resource_type: value })}
                  options={RESOURCE_TYPE_OPTIONS.map((item) => ({
                    value: item,
                    label: item === "全部" ? item : RESOURCE_LABELS[item] ?? item,
                  }))}
                  className="h-9 rounded-md"
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[var(--color-ink-subtle)]"
                  />
                  <input
                    value={searchInput}
                    onChange={(event) => setSearchInput(event.target.value)}
                    onKeyDown={(event) =>
                      event.key === "Enter" && updateFilters({ search: searchInput.trim() })
                    }
                    placeholder="操作人 / 公司 / 摘要"
                    className="input-ink w-full pr-8"
                  />
                </div>
              </FilterField>
              <FilterField label="开始日期">
                <input
                  type="date"
                  value={filters.start_date}
                  onChange={(event) => updateFilters({ start_date: event.target.value })}
                  className="input-ink font-mono"
                />
              </FilterField>
              <FilterField label="结束日期">
                <input
                  type="date"
                  value={filters.end_date}
                  onChange={(event) => updateFilters({ end_date: event.target.value })}
                  className="input-ink font-mono"
                />
              </FilterField>
              <div className="flex items-end gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setSearchInput("");
                    updateFilters({
                      action: "全部",
                      resource_type: "全部",
                      search: "",
                      start_date: firstDayOfMonthString(),
                      end_date: todayString(),
                    });
                  }}
                  className="btn-outline h-9"
                >
                  重置
                </button>
                <button
                  type="button"
                  onClick={() => updateFilters({ search: searchInput.trim() })}
                  className="btn-ink h-9"
                >
                  查询
                </button>
              </div>
            </div>
          </section>

          <section className="card-flat overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1020px] text-[13px]">
                <thead>
                  <tr className="border-b border-[var(--color-hairline)] bg-[var(--color-surface-muted)]">
                    <TH>时间</TH>
                    <TH>操作人</TH>
                    <TH>动作</TH>
                    <TH>资源</TH>
                    <TH>对象</TH>
                    <TH>摘要</TH>
                    <TH align="right">详情</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-20 text-center">
                        <Loader2 size={18} className="mx-auto animate-spin text-[var(--color-ink-subtle)]" />
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-20 text-center text-[var(--color-ink-subtle)]">
                        暂无平台审计日志
                      </td>
                    </tr>
                  ) : (
                    rows.map((log) => (
                      <tr key={log.id} className="border-t border-[var(--color-hairline)]">
                        <TD mono muted>
                          {formatDateTime(log.created_at)}
                        </TD>
                        <TD>{log.actor_name}</TD>
                        <TD>
                          <span className={actionPillClass(log.action)}>
                            {ACTION_LABELS[log.action] ?? log.action}
                          </span>
                        </TD>
                        <TD muted>{RESOURCE_LABELS[log.resource_type] ?? log.resource_type}</TD>
                        <TD>
                          <span className="font-medium">{log.resource_name || "-"}</span>
                          {log.resource_id ? (
                            <span className="mt-1 block font-mono text-[11px] text-[var(--color-ink-subtle)]">
                              {log.resource_id}
                            </span>
                          ) : null}
                        </TD>
                        <TD muted>{log.summary || "-"}</TD>
                        <TD align="right">
                          <button
                            type="button"
                            onClick={() => setSelectedLog(log)}
                            className="btn-ghost h-7 px-2 text-[12px]"
                          >
                            查看
                          </button>
                        </TD>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t border-[var(--color-hairline)] px-5 py-3 text-[12px] text-[var(--color-ink-muted)]">
              <span>
                第 {page + 1} / {totalPages} 页，共 {total} 条
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 0}
                  onClick={() => setPage((value) => Math.max(0, value - 1))}
                  className="btn-outline h-8 px-2 disabled:opacity-40"
                  aria-label="上一页"
                >
                  <ChevronLeft size={14} />
                </button>
                <button
                  type="button"
                  disabled={page + 1 >= totalPages}
                  onClick={() => setPage((value) => Math.min(totalPages - 1, value + 1))}
                  className="btn-outline h-8 px-2 disabled:opacity-40"
                  aria-label="下一页"
                >
                  <ChevronRight size={14} />
                </button>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

function AuditLogDetailPage({ log, onBack }: { log: AuditLog; onBack: () => void }) {
  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)]">
      <header className="flex items-center justify-between border-b border-[var(--color-hairline)] px-6 py-5 sm:px-10 lg:px-14">
        <div>
          <p className="label-caps mb-2">Audit Detail</p>
          <h1 className="text-[28px] font-medium tracking-tight">审计详情</h1>
        </div>
        <button type="button" onClick={onBack} className="btn-outline">
          返回列表
        </button>
      </header>
      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <section className="card-flat max-w-4xl overflow-hidden">
          <div className="grid gap-px bg-[var(--color-hairline)] md:grid-cols-2">
            <DetailItem label="时间" value={formatDateTime(log.created_at)} mono />
            <DetailItem label="操作人" value={log.actor_name} />
            <DetailItem label="动作" value={ACTION_LABELS[log.action] ?? log.action} />
            <DetailItem label="资源" value={RESOURCE_LABELS[log.resource_type] ?? log.resource_type} />
            <DetailItem label="对象" value={log.resource_name || "-"} />
            <DetailItem label="资源 ID" value={log.resource_id || "-"} mono />
          </div>
          <div className="border-t border-[var(--color-hairline)] p-5">
            <div className="label-caps mb-3">摘要</div>
            <p className="text-[14px] text-[var(--color-ink)]">{log.summary || "-"}</p>
          </div>
          <div className="border-t border-[var(--color-hairline)] p-5">
            <div className="label-caps mb-3">Detail</div>
            <pre className="max-h-[420px] overflow-auto rounded-md bg-[var(--color-surface-muted)] p-4 font-mono text-[12px] leading-6 text-[var(--color-ink-muted)]">
              {JSON.stringify(log.detail ?? {}, null, 2)}
            </pre>
          </div>
        </section>
      </div>
    </div>
  );
}

function FilterField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="label-caps mb-2 block">{label}</span>
      {children}
    </label>
  );
}

function StatCard({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="card-flat p-5">
      <div className="label-caps">{label}</div>
      <div
        className={`mt-3 text-[20px] font-semibold tracking-tight text-[var(--color-ink)] ${
          mono ? "font-mono text-[15px]" : ""
        }`}
      >
        {value}
      </div>
    </div>
  );
}

function DetailItem({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="bg-[var(--color-surface)] p-5">
      <div className="label-caps">{label}</div>
      <div className={`mt-2 text-[14px] text-[var(--color-ink)] ${mono ? "font-mono text-[12px]" : ""}`}>
        {value}
      </div>
    </div>
  );
}

function TH({
  children,
  align = "left",
}: {
  children: ReactNode;
  align?: "left" | "right";
}) {
  const alignClass = align === "right" ? "text-right" : "text-left";
  return (
    <th
      className={`px-4 py-3 ${alignClass} text-[11px] font-semibold uppercase tracking-[0.08em] text-[var(--color-ink-subtle)]`}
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
  align?: "left" | "right";
  muted?: boolean;
  mono?: boolean;
}) {
  const alignClass = align === "right" ? "text-right" : "text-left";
  return (
    <td
      className={`px-4 py-4 align-middle ${alignClass} ${
        muted ? "text-[var(--color-ink-muted)]" : "text-[var(--color-ink)]"
      } ${mono ? "font-mono text-[12px]" : ""}`}
    >
      {children}
    </td>
  );
}
