"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { ArchiveX, Boxes, CalendarRange, FileDown, Plus, Search, Trash2 } from "lucide-react";
import { PurchaseReturnOrderDialog, type PurchaseReturnDialogPayload } from "@/features/procurement/purchase-return/components";
import { PortalDropdown } from "@/shared/ui";
import { exportPurchaseReturnOrderDetailCsv, printPurchaseReturnOrder } from "@/features/documents/lib/document-output";
import {
  useConfirmExistingPurchaseReturnOrder,
  useConfirmNewPurchaseReturnOrder,
  useCreatePurchaseReturnDraft,
  useDeletePurchaseReturnDraft,
  usePurchaseReturnMeta,
  usePurchaseReturnOrder,
  usePurchaseReturnOrders,
  usePurchaseReturnStats,
  useUpdatePurchaseReturnDraft,
  useVoidPurchaseReturnOrder,
} from "@/features/procurement/purchase-return/hooks/usePurchaseReturnOrders";
import { formatPrice } from "@/shared/lib/utils";

const PAGE_SIZE = 10;

type DialogState =
  | { open: false; mode: "create"; orderId: null }
  | { open: true; mode: "create" | "edit" | "view"; orderId: string | null };

type ActionState =
  | { type: "delete"; orderId: string; orderNo: string }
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
  if (status === "已退货") return "pill pill-success";
  if (status === "已作废") return "pill pill-danger";
  return "pill pill-warning";
}

export default function PurchaseReturnPage() {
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

  const { data: stats } = usePurchaseReturnStats();
  const { data: meta } = usePurchaseReturnMeta();
  const { data: listData, isLoading } = usePurchaseReturnOrders({
    ...filters,
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE,
  });
  const createDraftMutation = useCreatePurchaseReturnDraft();
  const confirmNewMutation = useConfirmNewPurchaseReturnOrder();
  const updateDraftMutation = useUpdatePurchaseReturnDraft();
  const confirmExistingMutation = useConfirmExistingPurchaseReturnOrder();
  const deleteDraftMutation = useDeletePurchaseReturnDraft();
  const voidMutation = useVoidPurchaseReturnOrder();
  const detailQuery = usePurchaseReturnOrder(dialog.open && dialog.orderId ? dialog.orderId : null);

  const rows = listData?.items ?? [];
  const total = listData?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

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
      ["退货单号", "供应商", "总数量", "总金额", "状态", "退货时间"].join(","),
      ...rows.map((row) =>
        [
          row.order_no,
          row.supplier_name ?? "",
          row.total_quantity,
          row.total_amount,
          row.status,
          formatDateTime(row.return_at),
        ]
          .map((cell) => `"${String(cell).replace(/"/g, '""')}"`)
          .join(",")
      ),
    ].join("\n");
    const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `purchase-return-page-${page + 1}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function handleActionConfirm() {
    if (!actionState) return;
    if (actionState.type === "delete") {
      await deleteDraftMutation.mutateAsync(actionState.orderId);
    } else {
      await voidMutation.mutateAsync(actionState.orderId);
    }
    setActionState(null);
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <p className="label-caps mb-2.5">Procurement · 退货</p>
          <h1 className="text-4xl tracking-tight">采购退货台账</h1>
          <p className="mt-2 max-w-xl text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            清晰记录退回供应商的货品与金额，并同步库存与应付调整。
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/purchase-documents" className="btn-outline">
            采购单据
          </Link>
          <button onClick={exportCurrentPage} disabled={rows.length === 0} className="btn-outline disabled:opacity-50">
            <FileDown size={14} />
            导出当前页
          </button>
          <button onClick={() => setDialog({ open: true, mode: "create", orderId: null })} className="btn-ink">
            <Plus size={14} />
            新建退货单
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={<CalendarRange size={16} />} eyebrow="Today · 今日" label="今日退货单" value={String(stats?.today_return_count ?? "—")} tone="ink" />
            <StatCard icon={<Boxes size={16} />} eyebrow="Month · 本月" label="本月退货数量" value={String(stats?.month_return_quantity ?? "—")} tone="success" />
            <StatCard icon={<ArchiveX size={16} />} eyebrow="Drafts · 草稿" label="当前草稿单" value={String(stats?.draft_count ?? "—")} tone="warning" />
            <StatCard
              icon={<ArchiveX size={16} />}
              eyebrow="Amount · 金额"
              label="本月退货金额"
              value={stats ? `¥${formatPrice(stats.month_return_amount)}` : "—"}
              tone="accent"
              mono
            />
          </section>

          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "草稿", "已退货", "已作废"].map((item) => ({ value: item, label: item }))}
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
                    placeholder="退货单号 / 供应商"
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

          <section className="card-flat overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4" style={{ borderBottom: "1px solid var(--color-hairline)" }}>
              <div>
                <p className="label-caps mb-0.5">Returns · 退货列表</p>
                <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  共 <span className="font-mono tabular-nums">{total}</span> 条记录
                </p>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1020px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <TH>退货单号</TH>
                    <TH>供应商</TH>
                    <TH align="center">车型数</TH>
                    <TH align="center">总数量</TH>
                    <TH align="right">总金额</TH>
                    <TH align="center">状态</TH>
                    <TH>退货时间</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={8} className="py-20 text-center">
                        <div
                          className="inline-block h-5 w-5 animate-spin rounded-full border-2"
                          style={{ borderColor: "var(--color-hairline-strong)", borderTopColor: "transparent" }}
                        />
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="py-20 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                        暂无采购退货单
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr key={row.id} style={{ borderTop: "1px solid var(--color-hairline)" }}>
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
                          {formatDateTime(row.return_at)}
                        </TD>
                        <TD align="right">
                          <div className="flex justify-end gap-1.5">
                            {row.status === "草稿" ? (
                              <>
                                <button
                                  onClick={() => setDialog({ open: true, mode: "edit", orderId: row.id })}
                                  className="btn-ghost text-[12px]"
                                >
                                  编辑
                                </button>
                                <button
                                  onClick={() => setActionState({ type: "delete", orderId: row.id, orderNo: row.order_no })}
                                  className="btn-ghost text-[12px]"
                                  style={{ color: "var(--color-danger)" }}
                                >
                                  删除
                                </button>
                              </>
                            ) : (
                              <>
                                <button
                                  onClick={() => setDialog({ open: true, mode: "view", orderId: row.id })}
                                  className="btn-ghost text-[12px]"
                                >
                                  详情
                                </button>
                                {row.status === "已退货" ? (
                                  <button
                                    onClick={() => setActionState({ type: "void", orderId: row.id, orderNo: row.order_no })}
                                    className="btn-ghost text-[12px]"
                                    style={{ color: "var(--color-danger)" }}
                                  >
                                    作废
                                  </button>
                                ) : null}
                              </>
                            )}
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

      <PurchaseReturnOrderDialog
        open={dialog.open}
        mode={dialog.mode}
        order={detailQuery.data ?? null}
        meta={meta}
        busy={
          createDraftMutation.isPending ||
          updateDraftMutation.isPending ||
          confirmNewMutation.isPending ||
          confirmExistingMutation.isPending
        }
        onClose={() => setDialog({ open: false, mode: "create", orderId: null })}
        onSaveDraft={async (payload: PurchaseReturnDialogPayload) => {
          if (dialog.mode === "edit" && dialog.orderId) {
            await updateDraftMutation.mutateAsync({ id: dialog.orderId, payload });
            return;
          }
          await createDraftMutation.mutateAsync(payload);
        }}
        onConfirm={async (payload: PurchaseReturnDialogPayload) => {
          if (dialog.mode === "edit" && dialog.orderId) {
            await confirmExistingMutation.mutateAsync({ id: dialog.orderId, payload });
            return;
          }
          await confirmNewMutation.mutateAsync(payload);
        }}
        onExport={
          dialog.mode === "view" && detailQuery.data
            ? () => exportPurchaseReturnOrderDetailCsv(detailQuery.data)
            : undefined
        }
        onPrint={
          dialog.mode === "view" && detailQuery.data
            ? () => printPurchaseReturnOrder(detailQuery.data)
            : undefined
        }
      />

      {actionState ? (
        <div className="fixed inset-0 z-[60] overflow-y-auto px-4 py-6 animate-fade-in">
          <div
            className="absolute inset-0"
            style={{ backgroundColor: "rgba(10,10,10,0.45)" }}
            onClick={() => setActionState(null)}
          />
          <div className="relative flex min-h-full items-center justify-center">
            <div
              className="card-editorial relative w-full max-w-md p-8 animate-fade-in-up"
              style={{ borderRadius: "var(--radius-2xl)" }}
            >
              <div
                className="mx-auto mb-4 flex h-10 w-10 items-center justify-center"
                style={{
                  borderRadius: "var(--radius-md)",
                  backgroundColor: "var(--color-danger-wash)",
                  color: "var(--color-danger)",
                }}
              >
                <Trash2 size={16} />
              </div>
              <p className="label-caps mb-2 text-center">
                {actionState.type === "delete" ? "Delete · 删除" : "Void · 作废"}
              </p>
              <h3 className="text-center font-display text-[22px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                {actionState.type === "delete" ? "删除采购退货草稿？" : "作废采购退货单？"}
              </h3>
              <p className="mt-3 text-center text-[13px] leading-6" style={{ color: "var(--color-ink-muted)" }}>
                {actionState.type === "delete"
                  ? "删除后无法恢复，但不会影响库存。"
                  : "作废后会回滚本次退货造成的库存变化。"}
              </p>
              <div
                className="mt-4 px-4 py-3 text-[13px]"
                style={{
                  borderRadius: "var(--radius-lg)",
                  backgroundColor: "var(--color-surface-muted)",
                  color: "var(--color-ink-muted)",
                  border: "1px solid var(--color-hairline)",
                }}
              >
                单号：
                <span className="font-mono" style={{ color: "var(--color-ink)" }}>
                  {actionState.orderNo}
                </span>
              </div>
              <div className="mt-6 flex gap-2.5">
                <button onClick={() => setActionState(null)} className="btn-outline flex-1">
                  取消
                </button>
                <button
                  onClick={() => void handleActionConfirm()}
                  disabled={deleteDraftMutation.isPending || voidMutation.isPending}
                  className="btn-ink flex-1 disabled:opacity-60"
                  style={{ backgroundColor: "var(--color-danger)", borderColor: "var(--color-danger)" }}
                >
                  {actionState.type === "delete"
                    ? deleteDraftMutation.isPending
                      ? "处理中…"
                      : "确认删除"
                    : voidMutation.isPending
                      ? "处理中…"
                      : "确认作废"}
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
      <span className="label-caps">{label}</span>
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
