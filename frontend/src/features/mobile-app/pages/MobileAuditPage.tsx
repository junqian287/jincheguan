"use client";

import { AlertTriangle, ChevronDown, Clock3, FileSearch, Loader2, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useAuditLogs } from "@/features/admin/hooks/useAuditLogs";
import type { AuditLog, AuditLogFilters } from "@/features/admin/types/audit-log";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";

const DEFAULT_FILTERS: Partial<AuditLogFilters> = {
  action: "全部",
  resource_type: "全部",
  search: "",
  limit: 30,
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

export function MobileAuditPage() {
  const { user } = useAuth();
  const canViewAudit = hasPermission(user, "audit.view");
  const [filters, setFilters] = useState<Partial<AuditLogFilters>>(DEFAULT_FILTERS);
  const [searchDraft, setSearchDraft] = useState("");

  const auditQuery = useAuditLogs(filters, canViewAudit);
  const rows = useMemo(() => auditQuery.data?.items ?? [], [auditQuery.data?.items]);
  const actionOptions = useMemo(() => ["全部", ...Array.from(new Set(rows.map((item) => item.action))).filter(Boolean)], [rows]);
  const resourceOptions = useMemo(
    () => ["全部", ...Array.from(new Set(rows.map((item) => item.resource_type))).filter(Boolean)],
    [rows]
  );
  function updateFilters(partial: Partial<AuditLogFilters>) {
    setFilters((current) => ({ ...current, ...partial }));
  }

  function applySearch() {
    updateFilters({ search: searchDraft.trim() });
  }

  function resetFilters() {
    setFilters(DEFAULT_FILTERS);
    setSearchDraft("");
  }

  if (!canViewAudit) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice title="暂无审计权限" text="请联系管理员开通操作审计权限后再查看日志。" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">操作审计</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">查看最近操作、对象和操作者</div>
        </div>
        <div className="rounded-full bg-[#eef2ff] p-2 text-[#3730a3]">
          <FileSearch size={18} />
        </div>
      </header>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
          <input
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") applySearch();
            }}
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
            placeholder="搜索操作者、单号、对象名称"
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
            label="动作"
            value={String(filters.action ?? "全部")}
            onChange={(value) => updateFilters({ action: value })}
            options={actionOptions.map((item) => ({ value: item, label: item }))}
          />
          <MobileSelect
            label="对象"
            value={String(filters.resource_type ?? "全部")}
            onChange={(value) => updateFilters({ resource_type: value })}
            options={resourceOptions.map((item) => ({ value: item, label: item }))}
          />
        </div>
      </section>

      <section className="space-y-3 pb-2">
        {auditQuery.isLoading ? (
          <div className="flex items-center justify-center rounded-xl border border-[#e5e7eb] bg-white py-8 text-[13px] text-[#64748b]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            同步审计日志中
          </div>
        ) : auditQuery.isError ? (
          <Notice title="审计日志加载失败" text="请稍后重试，或检查当前账号的审计权限。" />
        ) : rows.length === 0 ? (
          <Notice title="暂无审计记录" text="当前筛选条件下没有操作日志。" />
        ) : (
          rows.map((item) => <AuditCard key={item.id} item={item} />)
        )}
      </section>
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

function AuditCard({ item }: { item: AuditLog }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-[#eef2ff] px-2 py-0.5 text-[11px] font-medium text-[#3730a3]">
              {item.action}
            </span>
            <span className="rounded-full bg-[#f8fafc] px-2 py-0.5 text-[11px] font-medium text-[#475569]">
              {item.resource_type}
            </span>
          </div>
          <div className="mt-2 text-[15px] font-semibold text-[#111827]">
            {item.resource_no || item.resource_name || item.summary || "操作记录"}
          </div>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {item.actor_name} · {formatDateTime(item.created_at)}
          </div>
        </div>
        <Clock3 className="mt-1 h-4 w-4 shrink-0 text-[#94a3b8]" />
      </div>
      {item.summary ? <div className="mt-3 rounded-lg bg-[#f8fafc] px-3 py-2 text-[12px] text-[#475569]">{item.summary}</div> : null}
    </article>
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
