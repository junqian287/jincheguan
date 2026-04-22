"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, FileSearch, Loader2, Search, X } from "lucide-react";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import { useAuth } from "@/components/layout/AuthProvider";
import { useAuditLogs } from "@/lib/hooks/useAuditLogs";
import { hasPermission } from "@/lib/permissions";
import type { AuditLog } from "@/types/audit-log";

const PAGE_SIZE = 20;
const ACTION_OPTIONS = ["全部", "create", "update", "delete", "confirm", "void", "pay", "adjust", "mark_inbound"];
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

export default function AuditLogsPage() {
  const { user } = useAuth();
  const canView = hasPermission(user, "audit.view");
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

  function updateFilters(partial: Partial<typeof filters>) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  if (!canView) {
    return (
      <div className="flex h-full items-center justify-center bg-gray-50 px-8">
        <div className="rounded-2xl border border-amber-200 bg-white px-8 py-10 text-center">
          <div className="text-base font-semibold text-gray-900">无权限访问操作审计</div>
          <div className="mt-2 text-sm text-gray-500">当前角色没有查看操作审计日志的权限。</div>
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="flex h-full flex-col bg-gray-50">
        <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
          <h1 className="text-sm font-semibold text-gray-900">操作审计</h1>
          <Link
            href="/settings"
            className="inline-flex items-center gap-2 rounded-xl border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 transition hover:bg-gray-50"
          >
            返回设置
          </Link>
        </header>

        <div className="flex-1 overflow-auto px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
          <div className="grid gap-4 md:grid-cols-3">
            <StatCard label="日志总数" value={String(stats.total)} />
            <StatCard label="当前页操作人" value={String(stats.actors)} />
            <StatCard label="最新操作" value={stats.latestAt ? formatDateTime(stats.latestAt) : "—"} />
          </div>

          <div className="mt-5 rounded-2xl border border-gray-100 bg-white p-5">
            <div className="grid gap-3 xl:grid-cols-[180px_200px_minmax(0,1fr)_160px_160px_auto]">
              <FilterField label="动作">
                <PortalDropdown
                  value={filters.action}
                  onChange={(value) => updateFilters({ action: value })}
                  options={ACTION_OPTIONS.map((item) => ({ value: item, label: item }))}
                  className="h-10"
                />
              </FilterField>
              <FilterField label="资源">
                <PortalDropdown
                  value={filters.resource_type}
                  onChange={(value) => updateFilters({ resource_type: value })}
                  options={RESOURCE_TYPE_OPTIONS.map((item) => ({ value: item, label: item }))}
                  className="h-10"
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                  <input
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && updateFilters({ search: searchInput.trim() })}
                    placeholder="操作人 / 单号 / 名称 / 摘要"
                    className="h-10 w-full rounded-xl border border-gray-200 pl-9 pr-3 text-sm"
                  />
                </div>
              </FilterField>
              <FilterField label="开始日期">
                <input
                  type="date"
                  value={filters.start_date}
                  onChange={(e) => updateFilters({ start_date: e.target.value })}
                  className="h-10 rounded-xl border border-gray-200 px-3 text-sm"
                />
              </FilterField>
              <FilterField label="结束日期">
                <input
                  type="date"
                  value={filters.end_date}
                  onChange={(e) => updateFilters({ end_date: e.target.value })}
                  className="h-10 rounded-xl border border-gray-200 px-3 text-sm"
                />
              </FilterField>
              <div className="flex items-end gap-2">
                <button
                  onClick={() => updateFilters({ search: searchInput.trim() })}
                  className="rounded-xl bg-gray-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-black"
                >
                  查询
                </button>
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
                  className="rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-700 transition hover:bg-gray-50"
                >
                  重置
                </button>
              </div>
            </div>
          </div>

          <div className="mt-5 overflow-hidden rounded-2xl border border-gray-100 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1180px] text-sm">
                <thead className="bg-gray-50 text-xs text-gray-500">
                  <tr>
                    <th className="px-4 py-3 text-left font-medium">时间</th>
                    <th className="px-4 py-3 text-left font-medium">操作人</th>
                    <th className="px-4 py-3 text-left font-medium">动作</th>
                    <th className="px-4 py-3 text-left font-medium">资源类型</th>
                    <th className="px-4 py-3 text-left font-medium">单号 / 名称</th>
                    <th className="px-4 py-3 text-left font-medium">摘要</th>
                    <th className="px-4 py-3 text-right font-medium">详情</th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-16 text-center text-gray-400">
                        <Loader2 size={20} className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : (rows ?? []).length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-16 text-center text-sm text-gray-400">
                        暂无符合条件的审计记录
                      </td>
                    </tr>
                  ) : (
                    (rows ?? []).map((row) => (
                      <tr key={row.id} className="border-t border-gray-100">
                        <td className="px-4 py-4 text-gray-600">{formatDateTime(row.created_at)}</td>
                        <td className="px-4 py-4 font-medium text-gray-900">{row.actor_name}</td>
                        <td className="px-4 py-4 text-gray-600">{row.action}</td>
                        <td className="px-4 py-4 text-gray-600">{row.resource_type}</td>
                        <td className="px-4 py-4 text-gray-600">
                          {row.resource_no || row.resource_name || "—"}
                        </td>
                        <td className="px-4 py-4 text-gray-600">{row.summary || "—"}</td>
                        <td className="px-4 py-4 text-right">
                          <button
                            onClick={() => setSelectedLog(row)}
                            className="inline-flex items-center gap-2 rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 transition hover:bg-gray-50"
                          >
                            <FileSearch size={14} />
                            查看
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between border-t border-gray-100 px-4 py-3 text-sm text-gray-500">
              <div>
                共 {total} 条，第 {page + 1} / {totalPages} 页
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setPage((prev) => Math.max(prev - 1, 0))}
                  disabled={page === 0}
                  className="inline-flex items-center gap-1 rounded-lg border border-gray-200 px-3 py-1.5 disabled:opacity-40"
                >
                  <ChevronLeft size={14} />
                  上一页
                </button>
                <button
                  onClick={() => setPage((prev) => Math.min(prev + 1, totalPages - 1))}
                  disabled={page >= totalPages - 1}
                  className="inline-flex items-center gap-1 rounded-lg border border-gray-200 px-3 py-1.5 disabled:opacity-40"
                >
                  下一页
                  <ChevronRight size={14} />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {selectedLog ? (
        <AuditLogDetailDialog log={selectedLog} onClose={() => setSelectedLog(null)} />
      ) : null}
    </>
  );
}

function FilterField({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5">
      <div className="text-xs font-medium text-gray-500">{label}</div>
      <div className="mt-2 text-lg font-semibold text-gray-900">{value}</div>
    </div>
  );
}

function AuditLogDetailDialog({
  log,
  onClose,
}: {
  log: AuditLog;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/40 px-4 py-6">
      <div className="flex min-h-full items-center justify-center">
        <div className="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
          <div className="flex items-start justify-between gap-4 border-b border-gray-100 px-6 py-5">
            <div>
              <div className="text-xl font-semibold text-gray-900">审计详情</div>
              <div className="mt-1 text-sm text-gray-500">{log.summary || "无摘要"}</div>
            </div>
            <button
              onClick={onClose}
              aria-label="关闭审计详情"
              className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
            >
              <X size={18} />
            </button>
          </div>

          <div className="overflow-auto px-6 py-5">
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              <DetailField label="时间" value={formatDateTime(log.created_at)} />
              <DetailField label="操作人" value={log.actor_name} />
              <DetailField label="动作" value={log.action} />
              <DetailField label="资源类型" value={log.resource_type} />
              <DetailField label="资源编号" value={log.resource_no || "—"} />
              <DetailField label="资源名称" value={log.resource_name || "—"} />
              <DetailField label="资源 ID" value={log.resource_id || "—"} />
              <DetailField label="日志 ID" value={log.id} />
            </div>

            <div className="mt-5">
              <div className="text-sm font-medium text-gray-700">详情 JSON</div>
              <pre className="mt-2 max-h-[420px] overflow-auto rounded-2xl bg-gray-950 p-4 text-xs leading-6 text-gray-100">
                {JSON.stringify(log.detail ?? {}, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function DetailField({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-gray-50/70 px-4 py-3">
      <div className="text-xs font-medium text-gray-500">{label}</div>
      <div className="mt-2 break-all text-sm text-gray-900">{value}</div>
    </div>
  );
}
