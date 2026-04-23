"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArchiveX, Boxes, CalendarRange, FileDown, Plus, Search, Wallet } from "lucide-react";
import { PurchaseOrderDialog, type PurchaseOrderDialogPayload } from "@/features/procurement/purchase-order/components";
import { PortalDropdown } from "@/shared/ui";
import { exportPurchaseOrderDetailCsv, printPurchaseOrder } from "@/features/documents/lib/document-output";
import {
  useConfirmExistingPurchaseOrder,
  useConfirmNewPurchaseOrder,
  useCreatePurchaseOrderDraft,
  useDeletePurchaseOrderDraft,
  useMarkPurchaseOrderInbound,
  usePurchaseOrder,
  usePurchaseOrderMeta,
  usePurchaseOrders,
  usePurchaseOrderStats,
  useUpdatePurchaseOrderDraft,
  useVoidPurchaseOrder,
} from "@/features/procurement/purchase-order/hooks/usePurchaseOrders";
import { cn, formatPrice } from "@/shared/lib/utils";
import type { PurchaseOrderMeta } from "@/features/procurement/purchase-order/types/purchase-order";

const PAGE_SIZE = 10;

type DialogState =
  | { open: false; mode: "create"; orderId: null }
  | { open: true; mode: "create" | "edit" | "view"; orderId: string | null };

type ActionState =
  | { type: "delete"; orderId: string; orderNo: string }
  | { type: "inbound"; orderId: string; orderNo: string }
  | { type: "void"; orderId: string; orderNo: string }
  | null;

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
  if (status === "已下单") return "bg-green-50 text-green-700 border-green-200";
  if (status === "已入库") return "bg-blue-50 text-blue-700 border-blue-200";
  if (status === "已作废") return "bg-red-50 text-red-600 border-red-200";
  return "bg-gray-100 text-gray-600 border-gray-200";
}

export default function PurchaseOrderPage() {
  const [filters, setFilters] = useState({
    status: "全部",
    supplier_name: "全部",
    search: "",
    start_date: firstDayOfMonthString(),
    end_date: todayString(),
  });
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);
  const [dialog, setDialog] = useState<DialogState>({ open: false, mode: "create", orderId: null });
  const [actionState, setActionState] = useState<ActionState>(null);

  const { data: stats } = usePurchaseOrderStats();
  const { data: meta } = usePurchaseOrderMeta();
  const { data: listData, isLoading } = usePurchaseOrders({
    ...filters,
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE,
  });
  const createDraftMutation = useCreatePurchaseOrderDraft();
  const confirmNewMutation = useConfirmNewPurchaseOrder();
  const updateDraftMutation = useUpdatePurchaseOrderDraft();
  const confirmExistingMutation = useConfirmExistingPurchaseOrder();
  const deleteDraftMutation = useDeletePurchaseOrderDraft();
  const markInboundMutation = useMarkPurchaseOrderInbound();
  const voidMutation = useVoidPurchaseOrder();
  const detailQuery = usePurchaseOrder(dialog.open && dialog.orderId ? dialog.orderId : null);

  const rows = listData?.items ?? [];
  const total = listData?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const dialogMeta = useMemo(
    (): PurchaseOrderMeta => ({
      suppliers: meta?.suppliers ?? [],
      handlers: meta?.handlers ?? [],
      product_options: meta?.product_options ?? [],
    }),
    [meta]
  );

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
      ["下单单号", "供应商", "总数量", "总金额", "状态", "下单时间"].join(","),
      ...rows.map((row) =>
        [
          row.order_no,
          row.supplier_name ?? "",
          row.total_quantity,
          row.total_amount,
          row.status,
          formatDateTime(row.ordered_at),
        ]
          .map((cell) => `"${String(cell).replace(/"/g, '""')}"`)
          .join(",")
      ),
    ].join("\n");
    const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `purchase-order-page-${page + 1}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function handleActionConfirm() {
    if (!actionState) return;
    if (actionState.type === "delete") {
      await deleteDraftMutation.mutateAsync(actionState.orderId);
    } else if (actionState.type === "inbound") {
      await markInboundMutation.mutateAsync(actionState.orderId);
    } else {
      await voidMutation.mutateAsync(actionState.orderId);
    }
    setActionState(null);
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <h1 className="text-sm font-semibold text-gray-900">采购下单</h1>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/finance"
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 text-sm font-medium text-gray-600 hover:bg-gray-50"
          >
            应付查看
          </Link>
          <button
            onClick={exportCurrentPage}
            disabled={rows.length === 0}
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-50"
          >
            <FileDown size={15} />
            导出当前页
          </button>
          <button
            onClick={() => setDialog({ open: true, mode: "create", orderId: null })}
            className="inline-flex h-10 items-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700"
          >
            <Plus size={15} />
            新增下单
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-8 py-5">
        <div className="space-y-5">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={<CalendarRange size={18} />} label="今日下单单" value={String(stats?.today_order_count ?? "—")} tone="blue" />
            <StatCard icon={<Boxes size={18} />} label="本月下单数量" value={String(stats?.month_order_quantity ?? "—")} tone="green" />
            <StatCard icon={<ArchiveX size={18} />} label="当前草稿单" value={String(stats?.draft_count ?? "—")} tone="amber" />
            <StatCard
              icon={<Wallet size={18} />}
              label="本月下单金额"
              value={stats ? `¥${formatPrice(stats.month_order_amount)}` : "—"}
              tone="rose"
            />
          </section>

          <section className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "草稿", "已下单", "已入库", "已作废"].map((item) => ({ value: item, label: item }))}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="供应商">
                <PortalDropdown
                  value={filters.supplier_name}
                  onChange={(value) => updateFilters({ supplier_name: value })}
                  options={["全部", ...(meta?.suppliers ?? [])].map((item) => ({ value: item, label: item }))}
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
                    placeholder="搜索下单单号或供应商"
                    className={cn(filterClassName, "pl-9")}
                  />
                </div>
              </FilterField>
              <button onClick={handleSearch} className="h-10 rounded-lg bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700">
                查询
              </button>
              <button onClick={handleReset} className="h-10 rounded-lg border border-gray-200 px-4 text-sm font-medium text-gray-600 hover:bg-gray-50">
                重置
              </button>
            </div>
          </section>

          <section className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm shadow-gray-100/60">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px] text-sm">
                <thead>
                  <tr className="bg-gray-50 text-xs text-gray-500">
                    <th className="px-4 py-3 text-left font-medium">下单单号</th>
                    <th className="px-4 py-3 text-left font-medium">供应商</th>
                    <th className="px-4 py-3 text-center font-medium">商品种类数</th>
                    <th className="px-4 py-3 text-center font-medium">总数量</th>
                    <th className="px-4 py-3 text-right font-medium">总金额</th>
                    <th className="px-4 py-3 text-center font-medium">状态</th>
                    <th className="px-4 py-3 text-left font-medium">下单时间</th>
                    <th className="px-4 py-3 text-right font-medium">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={8} className="px-4 py-16 text-center text-gray-400">
                        数据加载中...
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="px-4 py-16 text-center text-sm text-gray-400">
                        暂无采购下单
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr key={row.id} className="border-t border-gray-100">
                        <td className="px-4 py-4 font-medium text-gray-900">{row.order_no}</td>
                        <td className="px-4 py-4 text-gray-700">{row.supplier_name ?? "—"}</td>
                        <td className="px-4 py-4 text-center text-gray-600">{row.total_vehicle_types}</td>
                        <td className="px-4 py-4 text-center text-gray-600">{row.total_quantity}</td>
                        <td className="px-4 py-4 text-right font-medium text-gray-900">¥{formatPrice(row.total_amount)}</td>
                        <td className="px-4 py-4 text-center">
                          <span className={cn("rounded-full border px-2.5 py-1 text-xs font-medium", getStatusStyle(row.status))}>
                            {row.status}
                          </span>
                        </td>
                        <td className="px-4 py-4 text-gray-500">
                          {formatDateTime(row.inbound_at ?? row.confirmed_at ?? row.ordered_at)}
                        </td>
                        <td className="px-4 py-4">
                          <div className="flex justify-end gap-2">
                            <button
                              onClick={() =>
                                setDialog({
                                  open: true,
                                  mode: row.status === "草稿" ? "edit" : "view",
                                  orderId: row.id,
                                })
                              }
                              className="rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 transition hover:bg-gray-50"
                            >
                              {row.status === "草稿" ? "编辑" : "查看"}
                            </button>
                            {row.status === "已下单" ? (
                              <button
                                onClick={() => setActionState({ type: "inbound", orderId: row.id, orderNo: row.order_no })}
                                className="rounded-lg border border-blue-200 px-3 py-1.5 text-xs text-blue-600 transition hover:bg-blue-50"
                              >
                                标记入库
                              </button>
                            ) : null}
                            {row.status === "草稿" ? (
                              <button
                                onClick={() => setActionState({ type: "delete", orderId: row.id, orderNo: row.order_no })}
                                className="rounded-lg border border-red-200 px-3 py-1.5 text-xs text-red-600 transition hover:bg-red-50"
                              >
                                删除
                              </button>
                            ) : row.status !== "已作废" ? (
                              <button
                                onClick={() => setActionState({ type: "void", orderId: row.id, orderNo: row.order_no })}
                                className="rounded-lg border border-red-200 px-3 py-1.5 text-xs text-red-600 transition hover:bg-red-50"
                              >
                                作废
                              </button>
                            ) : null}
                          </div>
                        </td>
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
          </section>
        </div>
      </div>

      <PurchaseOrderDialog
        open={dialog.open}
        mode={dialog.mode}
        order={detailQuery.data ?? null}
        meta={dialogMeta}
        busy={
          createDraftMutation.isPending ||
          confirmNewMutation.isPending ||
          updateDraftMutation.isPending ||
          confirmExistingMutation.isPending
        }
        onClose={() => setDialog({ open: false, mode: "create", orderId: null })}
        onSaveDraft={async (payload: PurchaseOrderDialogPayload) => {
          if (dialog.mode === "edit" && dialog.orderId) {
            await updateDraftMutation.mutateAsync({ id: dialog.orderId, payload });
            return;
          }
          await createDraftMutation.mutateAsync(payload);
        }}
        onConfirm={async (payload: PurchaseOrderDialogPayload) => {
          if (dialog.mode === "edit" && dialog.orderId) {
            await confirmExistingMutation.mutateAsync({ id: dialog.orderId, payload });
            return;
          }
          await confirmNewMutation.mutateAsync(payload);
        }}
        onExport={
          dialog.mode === "view" && detailQuery.data
            ? () => exportPurchaseOrderDetailCsv(detailQuery.data)
            : undefined
        }
        onPrint={
          dialog.mode === "view" && detailQuery.data
            ? () => printPurchaseOrder(detailQuery.data)
            : undefined
        }
      />

      {actionState ? (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-black/40 px-4 py-6">
          <div className="flex min-h-full items-center justify-center">
            <div className="w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl">
            <h3 className="text-center text-lg font-semibold text-gray-900">
              {actionState.type === "delete"
                ? "删除下单草稿？"
                : actionState.type === "inbound"
                  ? "标记采购单已入库？"
                  : "作废采购下单？"}
            </h3>
            <p className="mt-3 text-center text-sm leading-6 text-gray-500">
              {actionState.type === "delete"
                ? `删除后将无法恢复草稿 ${actionState.orderNo}。`
                : actionState.type === "inbound"
                  ? `确认后将把采购单 ${actionState.orderNo} 标记为已入库。`
                : `作废后会回滚该下单对应的未结清应付，单号：${actionState.orderNo}。`}
            </p>
            <div className="mt-6 flex justify-center gap-3">
              <button
                onClick={() => setActionState(null)}
                className="rounded-xl border border-gray-200 px-4 py-2 text-sm text-gray-700"
              >
                取消
              </button>
              <button
                onClick={() => void handleActionConfirm()}
                disabled={deleteDraftMutation.isPending || voidMutation.isPending || markInboundMutation.isPending}
                className={cn(
                  "inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium text-white disabled:opacity-60",
                  actionState.type === "inbound" ? "bg-blue-600" : "bg-red-600"
                )}
              >
                {(deleteDraftMutation.isPending || voidMutation.isPending || markInboundMutation.isPending) ? "处理中..." : "确认"}
              </button>
            </div>
            </div>
          </div>
        </div>
      ) : null}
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

function StatCard({
  icon,
  label,
  value,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  tone: "blue" | "green" | "amber" | "rose";
}) {
  const toneClassName =
    tone === "blue"
      ? "bg-blue-50 text-blue-600"
      : tone === "green"
        ? "bg-green-50 text-green-600"
        : tone === "amber"
          ? "bg-amber-50 text-amber-600"
          : "bg-rose-50 text-rose-600";

  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-sm text-gray-500">{label}</div>
          <div className="mt-3 text-2xl font-semibold text-gray-900">{value}</div>
        </div>
        <div className={cn("flex h-10 w-10 items-center justify-center rounded-2xl", toneClassName)}>{icon}</div>
      </div>
    </div>
  );
}

const filterClassName =
  "h-10 min-w-[160px] rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-700 outline-none transition focus:border-blue-300 focus:ring-2 focus:ring-blue-100";
