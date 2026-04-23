"use client";

import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import { ArchiveX, Boxes, CalendarRange, FileDown, FileText, Search } from "lucide-react";
import { PortalDropdown } from "@/shared/ui";
import {
  usePurchaseOrderMeta,
  usePurchaseOrders,
  usePurchaseOrderStats,
} from "@/features/procurement/purchase-order/hooks/usePurchaseOrders";
import {
  usePurchaseReturnMeta,
  usePurchaseReturnOrders,
  usePurchaseReturnStats,
} from "@/features/procurement/purchase-return/hooks/usePurchaseReturnOrders";
import { useStockInMeta, useStockInOrders, useStockInStats } from "@/features/procurement/stock-in/hooks/useStockInOrders";
import { formatPrice } from "@/shared/lib/utils";

const PAGE_SIZE = 10;
const FETCH_LIMIT = 200;
const DOCUMENT_TYPE_OPTIONS = ["全部", "采购下单", "采购入库", "采购退货", "采购换货"];

type PurchaseDocumentRow = {
  id: string;
  document_type: "采购下单" | "采购入库" | "采购退货";
  order_no: string;
  supplier_name: string | null;
  total_vehicle_types: number;
  total_quantity: number;
  total_amount: string;
  status: string;
  business_at: string;
  source_href: "/purchase-order" | "/stock-in" | "/purchase-return";
  source_label: string;
};

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function firstDayOfMonthString() {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10);
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusPill(status: string) {
  if (status === "已入库" || status === "已退货" || status === "已下单" || status === "已完成") return "pill pill-success";
  if (status === "已作废") return "pill pill-danger";
  if (status === "草稿") return "pill pill-warning";
  return "pill";
}

function documentTypePill(type: string) {
  if (type === "采购下单") return "pill pill-accent";
  if (type === "采购入库") return "pill pill-success";
  if (type === "采购退货") return "pill pill-danger";
  return "pill";
}

export default function PurchaseDocumentsPage() {
  const [filters, setFilters] = useState({
    document_type: "全部",
    status: "全部",
    supplier_name: "全部",
    search: "",
    start_date: firstDayOfMonthString(),
    end_date: todayString(),
  });
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);

  const includeInbound =
    filters.document_type === "全部" || filters.document_type === "采购入库";
  const includeOrder =
    filters.document_type === "全部" || filters.document_type === "采购下单";
  const includeReturn =
    filters.document_type === "全部" || filters.document_type === "采购退货";
  const onlyExchangeSelected = filters.document_type === "采购换货";

  const { data: orderStats } = usePurchaseOrderStats();
  const { data: orderMeta } = usePurchaseOrderMeta();
  const { data: orderList, isLoading: orderLoading } = usePurchaseOrders(
    includeOrder
      ? {
          status:
            filters.status === "全部" || ["草稿", "已下单", "已作废"].includes(filters.status)
              ? filters.status
              : "全部",
          supplier_name: filters.supplier_name,
          search: filters.search,
          start_date: filters.start_date,
          end_date: filters.end_date,
          skip: 0,
          limit: FETCH_LIMIT,
        }
      : { skip: 0, limit: 1 }
  );

  const { data: inboundStats } = useStockInStats();
  const { data: inboundMeta } = useStockInMeta();
  const { data: inboundList, isLoading: inboundLoading } = useStockInOrders(
    includeInbound
      ? {
          status:
            filters.status === "全部" || ["草稿", "已入库", "已作废"].includes(filters.status)
              ? filters.status
              : "全部",
          supplier_name: filters.supplier_name,
          search: filters.search,
          start_date: filters.start_date,
          end_date: filters.end_date,
          skip: 0,
          limit: FETCH_LIMIT,
        }
      : { skip: 0, limit: 1 }
  );

  const { data: returnStats } = usePurchaseReturnStats();
  const { data: returnMeta } = usePurchaseReturnMeta();
  const { data: returnList, isLoading: returnLoading } = usePurchaseReturnOrders(
    includeReturn
      ? {
          status:
            filters.status === "全部" || ["草稿", "已退货", "已作废"].includes(filters.status)
              ? filters.status
              : "全部",
          supplier_name: filters.supplier_name,
          search: filters.search,
          start_date: filters.start_date,
          end_date: filters.end_date,
          skip: 0,
          limit: FETCH_LIMIT,
        }
      : { skip: 0, limit: 1 }
  );

  const supplierOptions = useMemo(() => {
    return [
      "全部",
      ...new Set([...(orderMeta?.suppliers ?? []), ...(inboundMeta?.suppliers ?? []), ...(returnMeta?.suppliers ?? [])]),
    ];
  }, [orderMeta?.suppliers, inboundMeta?.suppliers, returnMeta?.suppliers]);

  const allRows = useMemo(() => {
    const rows: PurchaseDocumentRow[] = [];

    if (includeOrder) {
      rows.push(
        ...(orderList?.items ?? []).map((row) => ({
          id: row.id,
          document_type: "采购下单" as const,
          order_no: row.order_no,
          supplier_name: row.supplier_name,
          total_vehicle_types: row.total_vehicle_types,
          total_quantity: row.total_quantity,
          total_amount: row.total_amount,
          status: row.status,
          business_at: row.confirmed_at ?? row.ordered_at,
          source_href: "/purchase-order" as const,
          source_label: "前往下单",
        }))
      );
    }

    if (includeInbound) {
      rows.push(
        ...(inboundList?.items ?? []).map((row) => ({
          id: row.id,
          document_type: "采购入库" as const,
          order_no: row.order_no,
          supplier_name: row.supplier_name,
          total_vehicle_types: row.total_vehicle_types,
          total_quantity: row.total_quantity,
          total_amount: row.total_amount,
          status: row.status,
          business_at: row.confirmed_at ?? row.inbound_at,
          source_href: "/stock-in" as const,
          source_label: "前往入库",
        }))
      );
    }

    if (includeReturn) {
      rows.push(
        ...(returnList?.items ?? []).map((row) => ({
          id: row.id,
          document_type: "采购退货" as const,
          order_no: row.order_no,
          supplier_name: row.supplier_name,
          total_vehicle_types: row.total_vehicle_types,
          total_quantity: row.total_quantity,
          total_amount: row.total_amount,
          status: row.status,
          business_at: row.confirmed_at ?? row.return_at,
          source_href: "/purchase-return" as const,
          source_label: "前往退货",
        }))
      );
    }

    return rows.sort((a, b) => new Date(b.business_at).getTime() - new Date(a.business_at).getTime());
  }, [includeOrder, orderList?.items, includeInbound, inboundList?.items, includeReturn, returnList?.items]);

  const rows = onlyExchangeSelected ? [] : allRows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const total = onlyExchangeSelected ? 0 : allRows.length;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const isLoading = (includeOrder && orderLoading) || (includeInbound && inboundLoading) || (includeReturn && returnLoading);

  const stats = {
    todayCount: (orderStats?.today_order_count ?? 0) + (inboundStats?.today_confirmed_count ?? 0) + (returnStats?.today_return_count ?? 0),
    monthQuantity: (orderStats?.month_order_quantity ?? 0) + (inboundStats?.month_confirmed_quantity ?? 0) + (returnStats?.month_return_quantity ?? 0),
    draftCount: (orderStats?.draft_count ?? 0) + (inboundStats?.draft_count ?? 0) + (returnStats?.draft_count ?? 0),
    monthAmount:
      Number(orderStats?.month_order_amount ?? 0) +
      Number(inboundStats?.month_confirmed_amount ?? 0) +
      Number(returnStats?.month_return_amount ?? 0),
  };

  function updateFilters(
    partial: Partial<{
      document_type: string;
      status: string;
      supplier_name: string;
      search: string;
      start_date: string;
      end_date: string;
    }>
  ) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  function handleSearch() {
    updateFilters({ search: searchInput.trim() });
  }

  function handleReset() {
    setSearchInput("");
    setFilters({
      document_type: "全部",
      status: "全部",
      supplier_name: "全部",
      search: "",
      start_date: firstDayOfMonthString(),
      end_date: todayString(),
    });
    setPage(0);
  }

  function exportCurrentPage() {
    if (rows.length === 0) return;
    const csv = [
      ["单据类型", "单据编号", "供应商", "数量", "金额", "状态", "业务时间"].join(","),
      ...rows.map((row) =>
        [
          row.document_type,
          row.order_no,
          row.supplier_name ?? "",
          row.total_quantity,
          row.total_amount,
          row.status,
          formatDateTime(row.business_at),
        ]
          .map((cell) => `"${String(cell).replace(/"/g, '""')}"`)
          .join(",")
      ),
    ].join("\n");
    const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `purchase-documents-page-${page + 1}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <p className="label-caps mb-2.5">Procurement · 单据</p>
          <h1 className="text-4xl tracking-tight">采购单据汇总</h1>
          <p className="mt-2 max-w-xl text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            一站汇总下单、入库、退货与换货单据，按时间轴统一审阅与导出。
          </p>
        </div>
        <button onClick={exportCurrentPage} disabled={rows.length === 0} className="btn-outline disabled:opacity-50">
          <FileDown size={14} />
          导出当前页
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={<FileText size={16} />} eyebrow="Today · 今日" label="今日采购单据" value={String(stats.todayCount)} tone="ink" />
            <StatCard icon={<Boxes size={16} />} eyebrow="Month · 本月" label="本月采购数量" value={String(stats.monthQuantity)} tone="success" />
            <StatCard icon={<ArchiveX size={16} />} eyebrow="Drafts · 草稿" label="当前草稿单" value={String(stats.draftCount)} tone="warning" />
            <StatCard
              icon={<CalendarRange size={16} />}
              eyebrow="Amount · 金额"
              label="本月采购金额"
              value={`¥${formatPrice(stats.monthAmount)}`}
              tone="accent"
              mono
            />
          </section>

          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="单据类型">
                <PortalDropdown
                  value={filters.document_type}
                  onChange={(value) => updateFilters({ document_type: value })}
                  options={DOCUMENT_TYPE_OPTIONS.map((item) => ({ value: item, label: item }))}
                  className="input-ink min-w-[160px]"
                />
              </FilterField>
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "草稿", "已入库", "已退货", "已作废"].map((item) => ({ value: item, label: item }))}
                  className="input-ink min-w-[140px]"
                />
              </FilterField>
              <FilterField label="供应商">
                <PortalDropdown
                  value={filters.supplier_name}
                  onChange={(value) => updateFilters({ supplier_name: value })}
                  options={supplierOptions.map((item) => ({ value: item, label: item }))}
                  className="input-ink min-w-[180px]"
                />
              </FilterField>
              <FilterField label="开始日期">
                <input
                  type="date"
                  value={filters.start_date}
                  onChange={(e) => updateFilters({ start_date: e.target.value })}
                  className="input-ink font-mono min-w-[160px]"
                />
              </FilterField>
              <FilterField label="结束日期">
                <input
                  type="date"
                  value={filters.end_date}
                  onChange={(e) => updateFilters({ end_date: e.target.value })}
                  className="input-ink font-mono min-w-[160px]"
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-faint)" }}
                  />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder="单号 / 供应商"
                    className="input-ink min-w-[220px] pl-8"
                  />
                </div>
              </FilterField>
              <button onClick={handleSearch} className="btn-ink">
                查询
              </button>
              <button onClick={handleReset} className="btn-outline">
                重置
              </button>
            </div>

            {onlyExchangeSelected ? (
              <div
                className="mt-4 px-4 py-3 text-[13px]"
                style={{
                  borderRadius: "var(--radius-lg)",
                  border: "1px solid var(--color-warning-wash)",
                  backgroundColor: "var(--color-warning-wash)",
                  color: "var(--color-warning)",
                }}
              >
                当前"采购换货"还未接入真实业务数据；汇总表暂支持下单、入库与退货。
              </div>
            ) : null}
          </section>

          <section className="card-flat overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4" style={{ borderBottom: "1px solid var(--color-hairline)" }}>
              <div>
                <p className="label-caps mb-0.5">Documents · 单据流水</p>
                <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  共 <span className="font-mono tabular-nums">{total}</span> 条记录
                </p>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1100px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <TH>单据类型</TH>
                    <TH>单据编号</TH>
                    <TH>供应商</TH>
                    <TH align="center">车型数</TH>
                    <TH align="center">总数量</TH>
                    <TH align="right">总金额</TH>
                    <TH align="center">状态</TH>
                    <TH>业务时间</TH>
                    <TH align="right">来源</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading && !onlyExchangeSelected ? (
                    <tr>
                      <td colSpan={9} className="py-20 text-center">
                        <div
                          className="inline-block h-5 w-5 animate-spin rounded-full border-2"
                          style={{ borderColor: "var(--color-hairline-strong)", borderTopColor: "transparent" }}
                        />
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={9} className="py-20 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                        {onlyExchangeSelected ? "所选单据类型暂未接入数据" : "暂无匹配采购单据"}
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr key={`${row.document_type}-${row.id}`} style={{ borderTop: "1px solid var(--color-hairline)" }}>
                        <TD>
                          <span className={documentTypePill(row.document_type)}>{row.document_type}</span>
                        </TD>
                        <TD>
                          <span className="font-mono text-[13px]" style={{ color: "var(--color-ink)" }}>
                            {row.order_no}
                          </span>
                        </TD>
                        <TD>{row.supplier_name ?? "—"}</TD>
                        <TD align="center" mono>
                          {row.total_vehicle_types}
                        </TD>
                        <TD align="center" mono>
                          {row.total_quantity}
                        </TD>
                        <TD align="right" mono strong>
                          ¥{formatPrice(row.total_amount)}
                        </TD>
                        <TD align="center">
                          <span className={statusPill(row.status)}>{row.status}</span>
                        </TD>
                        <TD muted mono>
                          {formatDateTime(row.business_at)}
                        </TD>
                        <TD align="right">
                          <Link href={row.source_href} className="btn-ghost text-[12px]">
                            {row.source_label}
                          </Link>
                        </TD>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {total > 0 && !onlyExchangeSelected ? (
              <div
                className="flex items-center justify-between px-5 py-3 text-[12px]"
                style={{ borderTop: "1px solid var(--color-hairline)", color: "var(--color-ink-muted)" }}
              >
                <span className="font-mono tabular-nums">
                  {page * PAGE_SIZE + 1} – {Math.min((page + 1) * PAGE_SIZE, total)} / {total}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((prev) => Math.max(0, prev - 1))}
                    disabled={page === 0}
                    className="btn-outline text-[12px] disabled:opacity-40"
                  >
                    上一页
                  </button>
                  <span className="font-mono tabular-nums px-2">
                    {page + 1} / {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((prev) => Math.min(totalPages - 1, prev + 1))}
                    disabled={page >= totalPages - 1}
                    className="btn-outline text-[12px] disabled:opacity-40"
                  >
                    下一页
                  </button>
                </div>
              </div>
            ) : null}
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

function TH({ children, align = "left" }: { children: ReactNode; align?: "left" | "right" | "center" }) {
  return (
    <th
      className="label-caps px-4 py-3"
      style={{
        textAlign: align,
        color: "var(--color-ink-muted)",
        fontWeight: 500,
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
  mono,
  muted,
  strong,
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
  mono?: boolean;
  muted?: boolean;
  strong?: boolean;
}) {
  return (
    <td
      className={`px-4 py-4 ${mono ? "font-mono tabular-nums" : ""}`}
      style={{
        textAlign: align,
        color: muted ? "var(--color-ink-muted)" : "var(--color-ink)",
        fontWeight: strong ? 500 : 400,
      }}
    >
      {children}
    </td>
  );
}

function StatCard({
  icon,
  eyebrow,
  label,
  value,
  tone = "ink",
  mono,
}: {
  icon: ReactNode;
  eyebrow?: string;
  label: string;
  value: string;
  tone?: "ink" | "success" | "warning" | "accent" | "danger";
  mono?: boolean;
}) {
  const toneStyle: Record<string, { bg: string; color: string }> = {
    ink: { bg: "var(--color-ink-wash)", color: "var(--color-ink)" },
    success: { bg: "var(--color-success-wash)", color: "var(--color-success)" },
    warning: { bg: "var(--color-warning-wash)", color: "var(--color-warning)" },
    accent: { bg: "var(--color-accent-wash)", color: "var(--color-accent)" },
    danger: { bg: "var(--color-danger-wash)", color: "var(--color-danger)" },
  };
  const t = toneStyle[tone];
  return (
    <div className="card-flat p-5">
      <div className="flex items-start justify-between">
        <div>
          {eyebrow ? <p className="label-caps mb-1.5">{eyebrow}</p> : null}
          <div className="text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
            {label}
          </div>
          <div
            className={`mt-3 font-display tracking-tight ${mono ? "font-mono" : ""} tabular-nums`}
            style={{ color: "var(--color-ink)", fontSize: mono ? "22px" : "28px", lineHeight: 1.1 }}
          >
            {value}
          </div>
        </div>
        <div
          className="flex h-9 w-9 items-center justify-center"
          style={{ borderRadius: "var(--radius-md)", backgroundColor: t.bg, color: t.color }}
        >
          {icon}
        </div>
      </div>
    </div>
  );
}
