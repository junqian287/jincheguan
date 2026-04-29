"use client";

import Link from "next/link";
import { useState } from "react";
import type { LucideIcon } from "lucide-react";
import { ArrowRight, Boxes, CalendarRange, ClipboardList, Search, Wallet } from "lucide-react";
import { cn } from "@/shared/lib/utils";

interface StatItem {
  label: string;
  value: string;
  icon: LucideIcon;
}

interface RelatedLink {
  href: string;
  label: string;
  description: string;
}

interface OrderModuleScaffoldProps {
  title: string;
  searchPlaceholder: string;
  typeOptions: string[];
  partnerLabel: string;
  partnerOptions: string[];
  statusOptions: string[];
  stats: StatItem[];
  emptyTitle: string;
  emptyDescription: string;
  notice: string;
  relatedLinks: RelatedLink[];
}

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function firstDayOfMonthString() {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10);
}

function StatCard({ label, value, icon: Icon }: StatItem) {
  return (
    <div className="card-flat p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="label-caps">{label}</p>
          <div
            className="mt-2 font-display tracking-tight tabular-nums"
            style={{ fontSize: "28px", color: "var(--color-ink)" }}
          >
            {value}
          </div>
        </div>
        <div
          className="flex h-9 w-9 items-center justify-center"
          style={{
            borderRadius: "var(--radius-md)",
            backgroundColor: "var(--color-ink-wash)",
            color: "var(--color-ink)",
          }}
        >
          <Icon size={16} />
        </div>
      </div>
    </div>
  );
}

function FilterField({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="label-caps">{label}</label>
      {children}
    </div>
  );
}

const inputClassName = "input-ink min-w-[160px]";

export function OrderModuleScaffold({
  title,
  searchPlaceholder,
  typeOptions,
  partnerLabel,
  partnerOptions,
  statusOptions,
  stats,
  emptyTitle,
  emptyDescription,
  notice,
  relatedLinks,
}: OrderModuleScaffoldProps) {
  const [documentType, setDocumentType] = useState(typeOptions[0] ?? "全部");
  const [partner, setPartner] = useState(partnerOptions[0] ?? "全部");
  const [status, setStatus] = useState(statusOptions[0] ?? "全部");
  const [startDate, setStartDate] = useState(firstDayOfMonthString());
  const [endDate, setEndDate] = useState(todayString());
  const [search, setSearch] = useState("");

  function handleReset() {
    setDocumentType(typeOptions[0] ?? "全部");
    setPartner(partnerOptions[0] ?? "全部");
    setStatus(statusOptions[0] ?? "全部");
    setStartDate(firstDayOfMonthString());
    setEndDate(todayString());
    setSearch("");
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex h-14 flex-shrink-0 items-center px-8"
        style={{ borderBottom: "1px solid var(--color-hairline)", backgroundColor: "var(--color-surface)" }}
      >
        <p className="label-caps">{title}</p>
      </header>

      <div className="flex-1 overflow-auto px-8 py-6">
        <div className="space-y-5">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {stats.map((item) => (
              <StatCard key={item.label} {...item} />
            ))}
          </section>

          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="单据类型">
                <select value={documentType} onChange={(e) => setDocumentType(e.target.value)} className={inputClassName}>
                  {typeOptions.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </FilterField>
              <FilterField label={partnerLabel}>
                <select value={partner} onChange={(e) => setPartner(e.target.value)} className={inputClassName}>
                  {partnerOptions.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </FilterField>
              <FilterField label="状态">
                <select value={status} onChange={(e) => setStatus(e.target.value)} className={inputClassName}>
                  {statusOptions.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </FilterField>
              <FilterField label="开始日期">
                <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className={inputClassName} />
              </FilterField>
              <FilterField label="结束日期">
                <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className={inputClassName} />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search
                    size={14}
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-faint)" }}
                  />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder={searchPlaceholder}
                    className={cn(inputClassName, "pr-9")}
                  />
                </div>
              </FilterField>
              <button className="btn-ink">查询</button>
              <button onClick={handleReset} className="btn-outline">
                重置
              </button>
            </div>
          </section>

          <section className="card-flat overflow-hidden">
            <div
              className="px-5 py-4"
              style={{ borderBottom: "1px solid var(--color-hairline)" }}
            >
              <p className="label-caps">单据列表</p>
            </div>

            <div className="px-5 py-10">
              <div
                className="px-6 py-12 text-center"
                style={{
                  borderRadius: "var(--radius-lg)",
                  border: "1px dashed var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                }}
              >
                <div
                  className="mx-auto flex h-12 w-12 items-center justify-center"
                  style={{
                    borderRadius: "var(--radius-md)",
                    backgroundColor: "var(--color-surface)",
                    color: "var(--color-ink-faint)",
                    boxShadow: "var(--shadow-sm)",
                  }}
                >
                  <ClipboardList size={20} />
                </div>
                <h2
                  className="mt-4 font-display tracking-tight"
                  style={{ fontSize: "20px", color: "var(--color-ink)" }}
                >
                  {emptyTitle}
                </h2>
                <p className="mt-2 text-[13px] leading-6" style={{ color: "var(--color-ink-muted)" }}>
                  {emptyDescription}
                </p>
                <p
                  className="mt-4 inline-flex px-3 py-1 text-[11.5px]"
                  style={{
                    borderRadius: "var(--radius-full)",
                    backgroundColor: "var(--color-surface)",
                    color: "var(--color-ink-muted)",
                    boxShadow: "var(--shadow-sm)",
                  }}
                >
                  {notice}
                </p>
              </div>
            </div>
          </section>

          <section className="card-flat p-5">
            <p className="label-caps">相关入口</p>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              {relatedLinks.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="flex items-center justify-between px-4 py-4 transition-colors"
                  style={{
                    borderRadius: "var(--radius-md)",
                    border: "1px solid var(--color-hairline)",
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                    e.currentTarget.style.borderColor = "var(--color-ink-faint)";
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.backgroundColor = "transparent";
                    e.currentTarget.style.borderColor = "var(--color-hairline)";
                  }}
                >
                  <div>
                    <div className="text-[13px]" style={{ color: "var(--color-ink)" }}>
                      {item.label}
                    </div>
                    <div className="mt-1 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                      {item.description}
                    </div>
                  </div>
                  <ArrowRight size={14} style={{ color: "var(--color-ink-faint)" }} />
                </Link>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

export const orderModuleIcons = {
  count: ClipboardList,
  quantity: Boxes,
  amount: Wallet,
  pending: CalendarRange,
} as const;
