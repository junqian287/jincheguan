"use client";

import { useMemo, useState } from "react";
import {
  ArchiveX,
  Boxes,
  CalendarRange,
  FileDown,
  Loader2,
  NotebookPen,
  Plus,
  Search,
} from "lucide-react";
import { StockOutOrderDialog, type DialogPayload } from "@/components/stock-out/StockOutOrderDialog";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import { exportStockOutOrderDetailCsv, printStockOutOrder } from "@/lib/document-output";
import {
  useConfirmExistingStockOutOrder,
  useConfirmNewStockOutOrder,
  useCreateStockOutDraft,
  useStockOutMeta,
  useStockOutOrder,
  useStockOutOrders,
  useStockOutStats,
  useUpdateStockOutDraft,
} from "@/lib/hooks/useStockOutOrders";
import {
  getCounterpartyLabelForBusiness,
  type SalesBusinessType,
} from "@/lib/business";
import { formatPrice } from "@/lib/utils";
import type {
  StockOutMeta,
  StockOutOrderDetail,
  StockOutOrderStatus,
  StockOutSpecialStatus,
} from "@/types/stock-out";

const PAGE_SIZE = 10;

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

function getStatusStyle(status: StockOutOrderStatus) {
  if (status === "已出库") return "bg-green-50 text-green-700 border-green-200";
  if (status === "已作废") return "bg-red-50 text-red-600 border-red-200";
  return "bg-gray-100 text-gray-600 border-gray-200";
}

function getSpecialStatusStyle(status: StockOutSpecialStatus) {
  if (status === "已退货") return "bg-amber-50 text-amber-700 border-amber-200";
  if (status === "部分退货") return "bg-blue-50 text-blue-700 border-blue-200";
  if (status === "已换货") return "bg-violet-50 text-violet-700 border-violet-200";
  if (status === "部分换货") return "bg-cyan-50 text-cyan-700 border-cyan-200";
  if (status === "已退换") return "bg-rose-50 text-rose-700 border-rose-200";
  if (status === "部分退换") return "bg-orange-50 text-orange-700 border-orange-200";
  return "bg-gray-100 text-gray-600 border-gray-200";
}

type DialogState =
  | { open: false; mode: "create"; orderId: null }
  | { open: true; mode: "create" | "edit" | "view"; orderId: string | null };

export function StockOutPageContent({
  businessType,
  exportPrefix = "stock-out",
}: {
  businessType: SalesBusinessType;
  exportPrefix?: string;
}) {
  const customerLabel = getCounterpartyLabelForBusiness(businessType);
  const [filters, setFilters] = useState({
    status: "全部",
    customer_name: "全部",
    search: "",
    start_date: firstDayOfMonthString(),
    end_date: todayString(),
  });
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);
  const [dialog, setDialog] = useState<DialogState>({ open: false, mode: "create", orderId: null });
  const [dialogSeed, setDialogSeed] = useState<StockOutOrderDetail | null>(null);

  const { data: stats } = useStockOutStats(businessType);
  const { data: meta } = useStockOutMeta(businessType);
  const { data: listData, isLoading } = useStockOutOrders({
    ...filters,
    outbound_type: businessType,
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE,
  });
  const detailQuery = useStockOutOrder(dialog.open && dialog.orderId ? dialog.orderId : null);

  const createDraftMutation = useCreateStockOutDraft();
  const updateDraftMutation = useUpdateStockOutDraft();
  const confirmNewMutation = useConfirmNewStockOutOrder();
  const confirmExistingMutation = useConfirmExistingStockOutOrder();

  const total = listData?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const rows = listData?.items ?? [];
  const dialogMeta: StockOutMeta | undefined = useMemo(
    () =>
      meta
        ? meta
        : {
            accounts: [],
            customers: [],
            handlers: [],
            warehouses: [],
            outbound_types: [businessType],
            product_options: [],
          },
    [businessType, meta]
  );
  const dialogOrder =
    dialog.open && dialog.orderId
      ? detailQuery.data ?? (dialogSeed?.id === dialog.orderId ? dialogSeed : null)
      : null;
  const dialogBusy =
    createDraftMutation.isPending ||
    updateDraftMutation.isPending ||
    confirmNewMutation.isPending ||
    confirmExistingMutation.isPending;

  function updateFilters(partial: Partial<typeof filters>) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  function handleSearch() {
    updateFilters({ search: searchInput.trim() });
  }

  function handleReset() {
    setSearchInput("");
    setFilters({
      status: "全部",
      customer_name: "全部",
      search: "",
      start_date: firstDayOfMonthString(),
      end_date: todayString(),
    });
  }

  async function handleSaveDraft(payload: DialogPayload) {
    if (dialog.mode === "edit" && dialog.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: dialog.orderId, payload });
      setDialogSeed(detail);
      return detail;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    setDialogSeed(detail);
    setDialog({ open: true, mode: "edit", orderId: detail.id });
    return detail;
  }

  async function handleConfirm(payload: DialogPayload) {
    if (dialog.mode === "edit" && dialog.orderId) {
      const detail = await confirmExistingMutation.mutateAsync({ id: dialog.orderId, payload });
      setDialog({ open: false, mode: "create", orderId: null });
      return detail;
    }
    const detail = await confirmNewMutation.mutateAsync(payload);
    setDialog({ open: false, mode: "create", orderId: null });
    return detail;
  }

  function exportCurrentPage() {
    if (rows.length === 0) return;
    const csv = [
      ["出库单号", "类型", customerLabel, "总数量", "总金额", "状态", "出库时间"].join(","),
      ...rows.map((row) =>
        [
          row.order_no,
          row.outbound_type,
          row.customer_name ?? "",
          row.total_quantity,
          row.total_amount,
          row.status,
          formatDateTime(row.outbound_at),
        ]
          .map((cell) => `"${String(cell).replace(/"/g, '""')}"`)
          .join(",")
      ),
    ].join("\n");
    const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${exportPrefix}-page-${page + 1}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <h1 className="text-sm font-semibold text-gray-900">出库</h1>
        <div className="flex items-center gap-3">
          <button
            onClick={exportCurrentPage}
            className="inline-flex items-center gap-2 rounded-xl border border-gray-200 bg-white px-4 py-2.5 text-sm text-gray-700 transition hover:bg-gray-50"
          >
            <FileDown size={16} />
            导出当前页
          </button>
          <button
            onClick={() => {
              setDialogSeed(null);
              setDialog({ open: true, mode: "create", orderId: null });
            }}
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700"
          >
            <Plus size={16} />
            新建出库单
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <StatCard icon={Boxes} label="今日已出库单数" value={String(stats?.today_confirmed_count ?? 0)} />
          <StatCard icon={CalendarRange} label="本月已出库数量" value={`${stats?.month_confirmed_quantity ?? 0} 台`} />
          <StatCard icon={NotebookPen} label="草稿单数" value={String(stats?.draft_count ?? 0)} />
          <StatCard
            icon={ArchiveX}
            label="本月出库金额"
            value={formatPrice(Number(stats?.month_confirmed_amount ?? 0))}
          />
        </div>

        <div className="mt-5 rounded-2xl border border-gray-100 bg-white p-5">
          <div className="flex flex-wrap items-end gap-3">
            <FilterSelect
              label="状态"
              value={filters.status}
              options={["全部", "草稿", "已出库", "已作废"]}
              onChange={(value) => updateFilters({ status: value })}
            />
            <FilterSelect
              label={customerLabel}
              value={filters.customer_name}
              options={["全部", ...(meta?.customers ?? [])]}
              onChange={(value) => updateFilters({ customer_name: value })}
            />
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-gray-500">开始日期</label>
              <input
                type="date"
                value={filters.start_date}
                onChange={(e) => updateFilters({ start_date: e.target.value })}
                className="h-10 rounded-xl border border-gray-200 px-3 text-sm"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-gray-500">结束日期</label>
              <input
                type="date"
                value={filters.end_date}
                onChange={(e) => updateFilters({ end_date: e.target.value })}
                className="h-10 rounded-xl border border-gray-200 px-3 text-sm"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-gray-500">搜索</label>
              <div className="relative">
                <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                  placeholder={`单号 / ${customerLabel}`}
                  className="h-10 w-48 rounded-xl border border-gray-200 pl-9 pr-3 text-sm"
                />
              </div>
            </div>
            <button
              onClick={handleSearch}
              className="rounded-xl bg-gray-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-black"
            >
              搜索
            </button>
            <button
              onClick={handleReset}
              className="rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-700 transition hover:bg-gray-50"
            >
              重置
            </button>
          </div>
        </div>

        <div className="mt-5 overflow-hidden rounded-2xl border border-gray-100 bg-white">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1220px] text-sm">
              <thead className="bg-gray-50 text-xs text-gray-500">
                <tr>
                  <th className="px-4 py-3 text-left font-medium">出库单号</th>
                  <th className="px-4 py-3 text-left font-medium">类型</th>
                  <th className="px-4 py-3 text-left font-medium">{customerLabel}</th>
                  <th className="px-4 py-3 text-left font-medium">经办人</th>
                  <th className="px-4 py-3 text-center font-medium">数量</th>
                  <th className="px-4 py-3 text-right font-medium">金额</th>
                  <th className="px-4 py-3 text-left font-medium">状态</th>
                  <th className="px-4 py-3 text-left font-medium">特殊状态</th>
                  <th className="px-4 py-3 text-left font-medium">出库时间</th>
                </tr>
              </thead>
              <tbody>
                {isLoading ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-16 text-center text-gray-400">
                      <Loader2 size={20} className="mx-auto animate-spin" />
                    </td>
                  </tr>
                ) : rows.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-16 text-center text-sm text-gray-400">
                      暂无匹配出库单
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <tr
                      key={row.id}
                      onClick={() => setDialog({ open: true, mode: "view", orderId: row.id })}
                      className="cursor-pointer border-t border-gray-100 transition hover:bg-blue-50/40"
                    >
                      <td className="px-4 py-4 font-medium text-gray-900">{row.order_no}</td>
                      <td className="px-4 py-4 text-gray-600">{row.outbound_type}</td>
                      <td className="px-4 py-4 text-gray-600">{row.customer_name || "—"}</td>
                      <td className="px-4 py-4 text-gray-600">{row.handler_name || "—"}</td>
                      <td className="px-4 py-4 text-center text-gray-900">{row.total_quantity}</td>
                      <td className="px-4 py-4 text-right text-gray-900">{formatPrice(Number(row.total_amount))}</td>
                      <td className="px-4 py-4">
                        <span className={`rounded-full border px-2.5 py-1 text-xs font-medium ${getStatusStyle(row.status)}`}>
                          {row.status}
                        </span>
                      </td>
                      <td className="px-4 py-4">
                        {row.special_status === "无" ? null : (
                          <span className={`rounded-full border px-2.5 py-1 text-xs font-medium ${getSpecialStatusStyle(row.special_status)}`}>
                            {row.special_status}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-4 text-gray-500">{formatDateTime(row.outbound_at)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {total > 0 ? (
            <div className="flex items-center justify-between border-t border-gray-100 px-4 py-3 text-xs text-gray-500">
              <span>
                显示 {page * PAGE_SIZE + 1} 到 {Math.min((page + 1) * PAGE_SIZE, total)}，共 {total} 条
              </span>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setPage((prev) => Math.max(0, prev - 1))}
                  disabled={page === 0}
                  className="rounded-lg border border-gray-200 px-3 py-1.5 disabled:opacity-40"
                >
                  上一页
                </button>
                <span>
                  {page + 1} / {totalPages}
                </span>
                <button
                  onClick={() => setPage((prev) => Math.min(totalPages - 1, prev + 1))}
                  disabled={page >= totalPages - 1}
                  className="rounded-lg border border-gray-200 px-3 py-1.5 disabled:opacity-40"
                >
                  下一页
                </button>
              </div>
            </div>
          ) : null}
        </div>
      </div>

      <StockOutOrderDialog
        open={dialog.open}
        mode={dialog.mode}
        order={dialogOrder}
        meta={dialogMeta}
        businessType={businessType}
        customerLabel={customerLabel}
        busy={dialogBusy}
        onClose={() => {
          setDialog({ open: false, mode: "create", orderId: null });
        }}
        onSaveDraft={handleSaveDraft}
        onConfirm={handleConfirm}
        onExport={
          dialog.mode === "view" && dialogOrder
            ? () => exportStockOutOrderDetailCsv(dialogOrder)
            : undefined
        }
        onPrint={
          dialog.mode === "view" && dialogOrder
            ? () => printStockOutOrder(dialogOrder)
            : undefined
        }
      />
    </div>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Boxes;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5">
      <div className="flex items-center gap-3">
        <div className="rounded-xl bg-blue-50 p-3 text-blue-600">
          <Icon size={20} />
        </div>
        <div>
          <div className="text-xs text-gray-500">{label}</div>
          <div className="mt-1 text-2xl font-semibold text-gray-900">{value}</div>
        </div>
      </div>
    </div>
  );
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      <PortalDropdown
        value={value}
        onChange={onChange}
        options={options.map((item) => ({ value: item, label: item }))}
        className="h-10 rounded-xl"
      />
    </label>
  );
}
