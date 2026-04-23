"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArchiveX, Boxes, CalendarRange, FileDown, FileText, Search } from "lucide-react";
import { PortalDropdown } from "@/shared/ui";
import { getCounterpartyLabelForBusiness } from "@/features/sales/lib/business";
import { useSalesReturnMeta, useSalesReturnOrders, useSalesReturnStats } from "@/features/sales/sales-return/hooks/useSalesReturnOrders";
import { useStockOutMeta, useStockOutOrders, useStockOutStats } from "@/features/sales/stock-out/hooks/useStockOutOrders";
import { cn, formatPrice } from "@/shared/lib/utils";

const PAGE_SIZE = 10;
const FETCH_LIMIT = 200;
const DOCUMENT_TYPE_OPTIONS = ["全部", "销售出库", "销售退货", "销售换货"];

type SalesDocumentRow = {
  id: string;
  document_type: "销售出库" | "销售退货";
  order_no: string;
  outbound_type: string;
  customer_name: string | null;
  total_vehicle_types: number;
  total_quantity: number;
  total_amount: string;
  status: string;
  business_at: string;
  source_href: "/stock-out" | "/sales-return";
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

function getStatusStyle(status: string) {
  if (status === "已出库" || status === "已退货") return "bg-green-50 text-green-700 border-green-200";
  if (status === "已作废") return "bg-red-50 text-red-600 border-red-200";
  return "bg-gray-100 text-gray-600 border-gray-200";
}

function StatCard({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-sm text-gray-500">{label}</div>
          <div className="mt-3 text-2xl font-semibold text-gray-900">{value}</div>
        </div>
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-blue-50 text-blue-600">
          {icon}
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

const filterClassName =
  "h-10 min-w-[160px] rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-700 outline-none transition focus:border-blue-300 focus:ring-2 focus:ring-blue-100";

export default function SalesDocumentsPage() {
  const customerLabel = getCounterpartyLabelForBusiness("零售");
  const [filters, setFilters] = useState({
    document_type: "全部",
    status: "全部",
    outbound_type: "全部",
    customer_name: "全部",
    search: "",
    start_date: firstDayOfMonthString(),
    end_date: todayString(),
  });
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);

  const includeOutbound =
    filters.document_type === "全部" || filters.document_type === "销售出库";
  const includeReturn =
    filters.document_type === "全部" || filters.document_type === "销售退货";
  const onlyExchangeSelected = filters.document_type === "销售换货";

  const { data: outboundStats } = useStockOutStats("零售");
  const { data: outboundMeta } = useStockOutMeta("零售");
  const { data: outboundList, isLoading: outboundLoading } = useStockOutOrders(
    includeOutbound
      ? {
          status:
            filters.status === "全部" || ["草稿", "已出库", "已作废"].includes(filters.status)
              ? filters.status
              : "全部",
          outbound_type: "零售",
          customer_name: filters.customer_name,
          search: filters.search,
          start_date: filters.start_date,
          end_date: filters.end_date,
          skip: 0,
          limit: FETCH_LIMIT,
        }
      : { skip: 0, limit: 1 }
  );

  const { data: returnStats } = useSalesReturnStats("零售");
  const { data: returnMeta } = useSalesReturnMeta("零售");
  const { data: returnList, isLoading: returnLoading } = useSalesReturnOrders(
    includeReturn
      ? {
          status:
            filters.status === "全部" || ["草稿", "已退货", "已作废"].includes(filters.status)
              ? filters.status
              : "全部",
          customer_name: filters.customer_name,
          search: filters.search,
          start_date: filters.start_date,
          end_date: filters.end_date,
          skip: 0,
          limit: FETCH_LIMIT,
        }
      : { skip: 0, limit: 1 },
    "零售"
  );

  const customerOptions = useMemo(() => {
    return ["全部", ...new Set([...(outboundMeta?.customers ?? []), ...(returnMeta?.customers ?? [])])];
  }, [outboundMeta?.customers, returnMeta?.customers]);

  const allRows = useMemo(() => {
    const rows: SalesDocumentRow[] = [];

    if (includeOutbound) {
      rows.push(
        ...(outboundList?.items ?? []).map((row) => ({
          id: row.id,
          document_type: "销售出库" as const,
          order_no: row.order_no,
          outbound_type: row.outbound_type,
          customer_name: row.customer_name,
          total_vehicle_types: row.total_vehicle_types,
          total_quantity: row.total_quantity,
          total_amount: row.total_amount,
          status: row.status,
          business_at: row.confirmed_at ?? row.outbound_at,
          source_href: "/stock-out" as const,
          source_label: "前往出库",
        }))
      );
    }

    if (includeReturn) {
      rows.push(
        ...(returnList?.items ?? []).map((row) => ({
          id: row.id,
          document_type: "销售退货" as const,
          order_no: row.order_no,
          outbound_type: "退货",
          customer_name: row.customer_name,
          total_vehicle_types: row.total_vehicle_types,
          total_quantity: row.total_quantity,
          total_amount: row.total_amount,
          status: row.status,
          business_at: row.confirmed_at ?? row.return_at,
          source_href: "/sales-return" as const,
          source_label: "前往退货",
        }))
      );
    }

    return rows.sort((a, b) => new Date(b.business_at).getTime() - new Date(a.business_at).getTime());
  }, [includeOutbound, outboundList?.items, includeReturn, returnList?.items]);

  const rows = onlyExchangeSelected ? [] : allRows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const total = onlyExchangeSelected ? 0 : allRows.length;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const isLoading = (includeOutbound && outboundLoading) || (includeReturn && returnLoading);

  const stats = {
    todayCount: (outboundStats?.today_confirmed_count ?? 0) + (returnStats?.today_return_count ?? 0),
    monthQuantity: (outboundStats?.month_confirmed_quantity ?? 0) + (returnStats?.month_return_quantity ?? 0),
    draftCount: (outboundStats?.draft_count ?? 0) + (returnStats?.draft_count ?? 0),
    monthAmount:
      Number(outboundStats?.month_confirmed_amount ?? 0) + Number(returnStats?.month_return_amount ?? 0),
  };

  function updateFilters(
    partial: Partial<{
      document_type: string;
      status: string;
      outbound_type: string;
      customer_name: string;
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
      outbound_type: "全部",
      customer_name: "全部",
      search: "",
      start_date: firstDayOfMonthString(),
      end_date: todayString(),
    });
    setPage(0);
  }

  function exportCurrentPage() {
    if (rows.length === 0) return;
    const csv = [
      ["单据类型", "单据编号", "业务类型", "客户", "数量", "金额", "状态", "业务时间"].join(","),
      ...rows.map((row) =>
        [
          row.document_type,
          row.order_no,
          row.outbound_type,
          row.customer_name ?? "",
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
    link.download = `sales-documents-page-${page + 1}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <h1 className="text-sm font-semibold text-gray-900">销售单据</h1>
        <button
          onClick={exportCurrentPage}
          disabled={rows.length === 0}
          className="inline-flex h-10 items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-50"
        >
          <FileDown size={15} />
          导出当前页
        </button>
      </header>

      <div className="flex-1 overflow-auto px-8 py-5">
        <div className="space-y-5">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={<FileText size={18} />} label="今日销售单据" value={String(stats.todayCount)} />
            <StatCard icon={<Boxes size={18} />} label="本月销售数量" value={String(stats.monthQuantity)} />
            <StatCard icon={<ArchiveX size={18} />} label="当前草稿单" value={String(stats.draftCount)} />
            <StatCard icon={<CalendarRange size={18} />} label="本月销售金额" value={`¥${formatPrice(stats.monthAmount)}`} />
          </section>

          <section className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="单据类型">
                <PortalDropdown
                  value={filters.document_type}
                  onChange={(value) => updateFilters({ document_type: value })}
                  options={DOCUMENT_TYPE_OPTIONS.map((item) => ({ value: item, label: item }))}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="业务类型">
                <PortalDropdown
                  value={filters.outbound_type}
                  onChange={(value) => updateFilters({ outbound_type: value })}
                  options={["全部", ...(outboundMeta?.outbound_types ?? ["零售"])].map((item) => ({
                    value: item,
                    label: item,
                  }))}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label={customerLabel}>
                <PortalDropdown
                  value={filters.customer_name}
                  onChange={(value) => updateFilters({ customer_name: value })}
                  options={customerOptions.map((item) => ({ value: item, label: item }))}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "草稿", "已出库", "已退货", "已作废"].map((item) => ({
                    value: item,
                    label: item,
                  }))}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="开始日期">
                <input
                  type="date"
                  value={filters.start_date}
                  onChange={(e) => updateFilters({ start_date: e.target.value })}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="结束日期">
                <input
                  type="date"
                  value={filters.end_date}
                  onChange={(e) => updateFilters({ end_date: e.target.value })}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder={`搜索单号或${customerLabel}`}
                    className={cn(filterClassName, "pl-9")}
                  />
                </div>
              </FilterField>
              <button
                onClick={handleSearch}
                className="h-10 rounded-lg bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700"
              >
                查询
              </button>
              <button
                onClick={handleReset}
                className="h-10 rounded-lg border border-gray-200 px-4 text-sm font-medium text-gray-600 hover:bg-gray-50"
              >
                重置
              </button>
            </div>

            {onlyExchangeSelected ? (
              <div className="mt-4 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700">
                当前“销售换货”还未接入真实业务数据，销售单据现已支持汇总查询销售出库和销售退货。
              </div>
            ) : null}
          </section>

          <section className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm shadow-gray-100/60">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1160px] text-sm">
                <thead>
                  <tr className="bg-gray-50 text-xs text-gray-500">
                    <th className="px-4 py-3 text-left font-medium">单据类型</th>
                    <th className="px-4 py-3 text-left font-medium">单据编号</th>
                    <th className="px-4 py-3 text-left font-medium">业务类型</th>
                    <th className="px-4 py-3 text-left font-medium">客户</th>
                    <th className="px-4 py-3 text-center font-medium">商品种类数</th>
                    <th className="px-4 py-3 text-center font-medium">总数量</th>
                    <th className="px-4 py-3 text-right font-medium">总金额</th>
                    <th className="px-4 py-3 text-center font-medium">状态</th>
                    <th className="px-4 py-3 text-left font-medium">业务时间</th>
                    <th className="px-4 py-3 text-right font-medium">来源</th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading && !onlyExchangeSelected ? (
                    <tr>
                      <td colSpan={10} className="py-20 text-center text-gray-400">
                        <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={10} className="py-20 text-center text-sm text-gray-400">
                        {onlyExchangeSelected ? "所选单据类型暂未接入数据" : "暂无匹配销售单据"}
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr key={`${row.document_type}-${row.id}`} className="border-t border-gray-100">
                        <td className="px-4 py-4">
                          <span className="inline-flex rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-blue-600">
                            {row.document_type}
                          </span>
                        </td>
                        <td className="px-4 py-4 font-medium text-blue-700">{row.order_no}</td>
                        <td className="px-4 py-4 text-gray-700">{row.outbound_type}</td>
                        <td className="px-4 py-4 text-gray-700">{row.customer_name ?? "—"}</td>
                        <td className="px-4 py-4 text-center text-gray-700">{row.total_vehicle_types}</td>
                        <td className="px-4 py-4 text-center text-gray-700">{row.total_quantity}</td>
                        <td className="px-4 py-4 text-right font-medium text-gray-900">¥{formatPrice(row.total_amount)}</td>
                        <td className="px-4 py-4 text-center">
                          <span className={cn("inline-flex rounded-full border px-3 py-1 text-xs font-medium", getStatusStyle(row.status))}>
                            {row.status}
                          </span>
                        </td>
                        <td className="px-4 py-4 text-gray-600">{formatDateTime(row.business_at)}</td>
                        <td className="px-4 py-4 text-right">
                          <Link href={row.source_href} className="text-sm font-medium text-blue-600 hover:text-blue-700">
                            {row.source_label}
                          </Link>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {total > 0 && !onlyExchangeSelected ? (
              <div className="flex items-center justify-between border-t border-gray-100 px-4 py-3 text-xs text-gray-500">
                <span>
                  显示 {page * PAGE_SIZE + 1} 到 {Math.min((page + 1) * PAGE_SIZE, total)}，共 {total} 条记录
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((prev) => Math.max(0, prev - 1))}
                    disabled={page === 0}
                    className="h-8 rounded-lg border border-gray-200 px-3 disabled:opacity-40"
                  >
                    上一页
                  </button>
                  <span>
                    {page + 1} / {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((prev) => Math.min(totalPages - 1, prev + 1))}
                    disabled={page >= totalPages - 1}
                    className="h-8 rounded-lg border border-gray-200 px-3 disabled:opacity-40"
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
