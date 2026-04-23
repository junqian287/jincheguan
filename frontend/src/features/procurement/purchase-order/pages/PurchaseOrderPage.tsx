"use client";

import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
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
import { formatPrice } from "@/shared/lib/utils";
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

function statusPill(status: string) {
  if (status === "已下单") return "pill pill-success";
  if (status === "已入库") return "pill pill-accent";
  if (status === "已作废") return "pill pill-danger";
  if (status === "草稿") return "pill pill-warning";
  return "pill";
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
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header */}
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <p className="label-caps mb-2.5">Procurement · 采购下单</p>
          <h1 className="text-4xl tracking-tight">采购下单台账</h1>
          <p className="mt-2 max-w-xl text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            从草稿到入库，完整追踪每一笔采购订单的节奏与金额。
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/finance" className="btn-outline">
            应付查看
          </Link>
          <button onClick={exportCurrentPage} disabled={rows.length === 0} className="btn-outline disabled:opacity-50">
            <FileDown size={14} />
            导出当前页
          </button>
          <button onClick={() => setDialog({ open: true, mode: "create", orderId: null })} className="btn-ink">
            <Plus size={14} />
            新增下单
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          {/* Stat strip */}
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard
              icon={<CalendarRange size={16} />}
              eyebrow="Today · 今日"
              label="今日下单单"
              value={String(stats?.today_order_count ?? "—")}
              tone="ink"
            />
            <StatCard
              icon={<Boxes size={16} />}
              eyebrow="Month · 本月"
              label="本月下单数量"
              value={String(stats?.month_order_quantity ?? "—")}
              tone="success"
            />
            <StatCard
              icon={<ArchiveX size={16} />}
              eyebrow="Drafts · 草稿"
              label="当前草稿单"
              value={String(stats?.draft_count ?? "—")}
              tone="warning"
            />
            <StatCard
              icon={<Wallet size={16} />}
              eyebrow="Amount · 金额"
              label="本月下单金额"
              value={stats ? `¥${formatPrice(stats.month_order_amount)}` : "—"}
              tone="accent"
              mono
            />
          </section>

          {/* Filter bar */}
          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "草稿", "已下单", "已入库", "已作废"].map((item) => ({ value: item, label: item }))}
                  className="input-ink min-w-[160px]"
                />
              </FilterField>
              <FilterField label="供应商">
                <PortalDropdown
                  value={filters.supplier_name}
                  onChange={(value) => updateFilters({ supplier_name: value })}
                  options={["全部", ...(meta?.suppliers ?? [])].map((item) => ({ value: item, label: item }))}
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
                    placeholder="下单单号 / 供应商"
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
          </section>

          {/* Main table */}
          <section className="card-flat overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4" style={{ borderBottom: "1px solid var(--color-hairline)" }}>
              <div>
                <p className="label-caps mb-0.5">Orders · 订单列表</p>
                <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  共 <span className="font-mono tabular-nums">{total}</span> 条记录
                </p>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1020px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <TH>下单单号</TH>
                    <TH>供应商</TH>
                    <TH align="center">车型数</TH>
                    <TH align="center">总数量</TH>
                    <TH align="right">总金额</TH>
                    <TH align="center">状态</TH>
                    <TH>下单时间</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={8} className="py-16 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                        <span className="shimmer">数据加载中</span>
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="py-20 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                        暂无采购下单
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr
                        key={row.id}
                        className="transition-colors"
                        style={{ borderTop: "1px solid var(--color-hairline)" }}
                      >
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
                          {formatDateTime(row.inbound_at ?? row.confirmed_at ?? row.ordered_at)}
                        </TD>
                        <TD align="right">
                          <div className="flex justify-end gap-1.5">
                            <button
                              onClick={() =>
                                setDialog({
                                  open: true,
                                  mode: row.status === "草稿" ? "edit" : "view",
                                  orderId: row.id,
                                })
                              }
                              className="btn-ghost text-[12px]"
                            >
                              {row.status === "草稿" ? "编辑" : "查看"}
                            </button>
                            {row.status === "已下单" ? (
                              <button
                                onClick={() => setActionState({ type: "inbound", orderId: row.id, orderNo: row.order_no })}
                                className="btn-ghost text-[12px]"
                                style={{ color: "var(--color-accent)" }}
                              >
                                标记入库
                              </button>
                            ) : null}
                            {row.status === "草稿" ? (
                              <button
                                onClick={() => setActionState({ type: "delete", orderId: row.id, orderNo: row.order_no })}
                                className="btn-ghost text-[12px]"
                                style={{ color: "var(--color-danger)" }}
                              >
                                删除
                              </button>
                            ) : row.status !== "已作废" ? (
                              <button
                                onClick={() => setActionState({ type: "void", orderId: row.id, orderNo: row.order_no })}
                                className="btn-ghost text-[12px]"
                                style={{ color: "var(--color-danger)" }}
                              >
                                作废
                              </button>
                            ) : null}
                          </div>
                        </TD>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {total > 0 ? (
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
        <div
          className="fixed inset-0 z-50 overflow-y-auto px-4 py-6 animate-fade-in"
          style={{ backgroundColor: "rgba(10, 10, 10, 0.45)" }}
        >
          <div className="flex min-h-full items-center justify-center">
            <div className="card-editorial w-full max-w-md p-8 animate-fade-in-up" style={{ borderRadius: "var(--radius-2xl)" }}>
              <p className="label-caps mb-2 text-center">
                {actionState.type === "delete"
                  ? "Delete · 删除"
                  : actionState.type === "inbound"
                    ? "Inbound · 入库"
                    : "Void · 作废"}
              </p>
              <h3 className="text-center font-display text-[22px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                {actionState.type === "delete"
                  ? "删除下单草稿？"
                  : actionState.type === "inbound"
                    ? "标记采购单已入库？"
                    : "作废采购下单？"}
              </h3>
              <p className="mt-3 text-center text-[13px] leading-6" style={{ color: "var(--color-ink-muted)" }}>
                {actionState.type === "delete" ? (
                  <>
                    删除后将无法恢复草稿 <span className="font-mono">{actionState.orderNo}</span>。
                  </>
                ) : actionState.type === "inbound" ? (
                  <>
                    确认后将把采购单 <span className="font-mono">{actionState.orderNo}</span> 标记为已入库。
                  </>
                ) : (
                  <>
                    作废后会回滚该下单对应的未结清应付，单号：
                    <span className="font-mono">{actionState.orderNo}</span>。
                  </>
                )}
              </p>
              <div className="mt-7 flex justify-center gap-2.5">
                <button onClick={() => setActionState(null)} className="btn-outline">
                  取消
                </button>
                <button
                  onClick={() => void handleActionConfirm()}
                  disabled={deleteDraftMutation.isPending || voidMutation.isPending || markInboundMutation.isPending}
                  className="btn-ink disabled:opacity-60"
                  style={
                    actionState.type !== "inbound"
                      ? { backgroundColor: "var(--color-danger)", borderColor: "var(--color-danger)" }
                      : undefined
                  }
                >
                  {deleteDraftMutation.isPending || voidMutation.isPending || markInboundMutation.isPending
                    ? "处理中…"
                    : "确认"}
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : null}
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
