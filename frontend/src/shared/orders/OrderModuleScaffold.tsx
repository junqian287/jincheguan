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
    <div className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-sm text-gray-500">{label}</div>
          <div className="mt-3 text-2xl font-semibold text-gray-900">{value}</div>
        </div>
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-blue-50 text-blue-600">
          <Icon size={18} />
        </div>
      </div>
    </div>
  );
}

function FilterField({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-xs font-medium text-gray-500">{label}</label>
      {children}
    </div>
  );
}

const inputClassName =
  "h-10 min-w-[160px] rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-700 outline-none transition focus:border-blue-300 focus:ring-2 focus:ring-blue-100";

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
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex h-14 flex-shrink-0 items-center border-b border-gray-100 bg-white px-8">
        <h1 className="text-sm font-semibold text-gray-900">{title}</h1>
      </header>

      <div className="flex-1 overflow-auto px-8 py-5">
        <div className="space-y-5">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {stats.map((item) => (
              <StatCard key={item.label} {...item} />
            ))}
          </section>

          <section className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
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
                  <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder={searchPlaceholder}
                    className={cn(inputClassName, "pl-9")}
                  />
                </div>
              </FilterField>
              <button className="h-10 rounded-lg bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700">
                查询
              </button>
              <button
                onClick={handleReset}
                className="h-10 rounded-lg border border-gray-200 px-4 text-sm font-medium text-gray-600 hover:bg-gray-50"
              >
                重置
              </button>
            </div>

          </section>

          <section className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm shadow-gray-100/60">
            <div className="border-b border-gray-100 px-5 py-4">
              <div className="text-sm font-semibold text-gray-900">单据列表</div>
            </div>

            <div className="px-5 py-10">
              <div className="rounded-2xl border border-dashed border-gray-200 bg-gray-50/70 px-6 py-12 text-center">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-white text-gray-400 shadow-sm">
                  <ClipboardList size={24} />
                </div>
                <h2 className="mt-4 text-lg font-semibold text-gray-900">{emptyTitle}</h2>
                <p className="mt-2 text-sm leading-6 text-gray-500">{emptyDescription}</p>
                <p className="mt-4 inline-flex rounded-full bg-white px-3 py-1 text-xs text-gray-500 shadow-sm">
                  {notice}
                </p>
              </div>
            </div>
          </section>

          <section className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
            <div className="text-sm font-semibold text-gray-900">相关入口</div>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              {relatedLinks.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="flex items-center justify-between rounded-2xl border border-gray-200 px-4 py-4 transition hover:border-blue-200 hover:bg-blue-50/40"
                >
                  <div>
                    <div className="text-sm font-medium text-gray-900">{item.label}</div>
                    <div className="mt-1 text-xs text-gray-500">{item.description}</div>
                  </div>
                  <ArrowRight size={16} className="text-gray-300" />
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
