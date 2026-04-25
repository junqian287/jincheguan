"use client";

import { useMemo, useState, type ReactNode } from "react";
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
import { exportStockOutOrderDetailCsv, printStockOutOrder } from "@/features/documents/lib/document-output";
import {
  StockOutOrderDialog,
  type DialogPayload,
  type StockOutMeta,
  type StockOutOrderDetail,
  type StockOutOrderStatus,
  type StockOutSpecialStatus,
  useConfirmExistingStockOutOrder,
  useConfirmNewStockOutOrder,
  useCreateStockOutDraft,
  useStockOutMeta,
  useStockOutOrder,
  useStockOutOrders,
  useStockOutStats,
  useUpdateStockOutDraft,
} from "@/features/sales/stock-out";
import {
  getCounterpartyLabelForBusiness,
  type SalesBusinessType,
} from "@/features/sales/lib/business";
import { PortalDropdown } from "@/shared/ui";
import { formatPrice } from "@/shared/lib/utils";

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

function statusPill(status: StockOutOrderStatus) {
  if (status === "已出库") return "pill pill-success";
  if (status === "已作废") return "pill pill-danger";
  return "pill pill-warning";
}

function specialStatusPill(status: StockOutSpecialStatus) {
  if (status === "已退货" || status === "部分退货") return "pill pill-warning";
  if (status === "已换货" || status === "部分换货") return "pill pill-accent";
  if (status === "已退换" || status === "部分退换") return "pill pill-danger";
  return "pill";
}

type DialogState =
  | { open: false; mode: "create"; orderId: null }
  | { open: true; mode: "create" | "edit" | "view"; orderId: string | null };

export function StockOutPageContent({
  businessType,
  exportPrefix = "stock-out",
  eyebrow = "Sales · 出库",
  title = "销售出库台账",
  description = "记录每一笔出库单的状态与金额，支持退换货联动核查。",
}: {
  businessType: SalesBusinessType;
  exportPrefix?: string;
  eyebrow?: string;
  title?: string;
  description?: string;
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
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <p className="label-caps mb-2.5">{eyebrow}</p>
          <h1 className="text-4xl tracking-tight">{title}</h1>
          <p className="mt-2 max-w-xl text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            {description}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={exportCurrentPage} disabled={rows.length === 0} className="btn-outline disabled:opacity-50">
            <FileDown size={14} />
            导出当前页
          </button>
          <button
            onClick={() => {
              setDialogSeed(null);
              setDialog({ open: true, mode: "create", orderId: null });
            }}
            className="btn-ink"
          >
            <Plus size={14} />
            新建出库单
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={<Boxes size={16} />} eyebrow="Today · 今日" label="今日已出库单数" value={String(stats?.today_confirmed_count ?? 0)} tone="ink" />
            <StatCard
              icon={<CalendarRange size={16} />}
              eyebrow="Month · 本月"
              label="本月已出库数量"
              value={`${stats?.month_confirmed_quantity ?? 0} 台`}
              tone="success"
            />
            <StatCard icon={<NotebookPen size={16} />} eyebrow="Drafts · 草稿" label="草稿单数" value={String(stats?.draft_count ?? 0)} tone="warning" />
            <StatCard
              icon={<ArchiveX size={16} />}
              eyebrow="Amount · 金额"
              label="本月出库金额"
              value={`¥${formatPrice(Number(stats?.month_confirmed_amount ?? 0))}`}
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
                  options={["全部", "草稿", "已出库", "已作废"].map((item) => ({ value: item, label: item }))}
                  className="input-ink min-w-[140px]"
                />
              </FilterField>
              <FilterField label={customerLabel}>
                <PortalDropdown
                  value={filters.customer_name}
                  onChange={(value) => updateFilters({ customer_name: value })}
                  options={["全部", ...(meta?.customers ?? [])].map((item) => ({ value: item, label: item }))}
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
                    size={14}
                    className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-faint)" }}
                  />
                  <input
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder={`单号 / ${customerLabel}`}
                    className="input-ink input-ink-icon-left min-w-[220px]"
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
                <p className="label-caps mb-0.5">Outbound · 出库记录</p>
                <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  共 <span className="font-mono tabular-nums">{total}</span> 条记录
                </p>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1220px] text-[13px]">
                <thead>
                  <tr>
                    <TH>出库单号</TH>
                    <TH>类型</TH>
                    <TH>{customerLabel}</TH>
                    <TH>经办人</TH>
                    <TH align="center">数量</TH>
                    <TH align="right">金额</TH>
                    <TH>状态</TH>
                    <TH>特殊状态</TH>
                    <TH>出库时间</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={9} className="px-4 py-16 text-center">
                        <Loader2 size={18} className="mx-auto animate-spin" style={{ color: "var(--color-ink-faint)" }} />
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={9} className="px-4 py-16 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                        暂无匹配出库单
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr
                        key={row.id}
                        onClick={() => setDialog({ open: true, mode: "view", orderId: row.id })}
                        className="cursor-pointer transition-colors"
                        style={{ borderTop: "1px solid var(--color-hairline)" }}
                        onMouseEnter={(e) => (e.currentTarget.style.backgroundColor = "var(--color-surface-muted)")}
                        onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = "transparent")}
                      >
                        <TD>
                          <span className="font-mono text-[13px]" style={{ color: "var(--color-ink)" }}>
                            {row.order_no}
                          </span>
                        </TD>
                        <TD muted>{row.outbound_type}</TD>
                        <TD>{row.customer_name || "—"}</TD>
                        <TD muted>{row.handler_name || "—"}</TD>
                        <TD align="center" mono>
                          {row.total_quantity}
                        </TD>
                        <TD align="right" mono strong>
                          ¥{formatPrice(Number(row.total_amount))}
                        </TD>
                        <TD>
                          <span className={statusPill(row.status)}>{row.status}</span>
                        </TD>
                        <TD>{row.special_status === "无" ? null : <span className={specialStatusPill(row.special_status)}>{row.special_status}</span>}</TD>
                        <TD muted mono>
                          {formatDateTime(row.outbound_at)}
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
