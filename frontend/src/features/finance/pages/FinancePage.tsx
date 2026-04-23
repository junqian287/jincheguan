"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  Clock3,
  FileDown,
  Loader2,
  Paperclip,
  Pencil,
  Plus,
  Printer,
  Search,
  Trash2,
  TrendingDown,
  TrendingUp,
  Wallet,
  X,
} from "lucide-react";
import { toast } from "sonner";
import {
  type FinancialAging,
  type FinancialAgingEntryType,
  type FinancialAttachment,
  type FinancialEntryType,
  type FinancialFilters,
  type FinancialMeta,
  type FinancialPaymentPayload,
  type FinancialRecord,
  type FinancialRecordPayload,
  type FinancialRecordStatus,
  type FinancialStatement,
  type RelatedOrderType,
  useCreateFinancialRecord,
  useDeleteFinancialRecord,
  useFinancialAging,
  useFinancialMeta,
  useFinancialRelatedOrderOptions,
  useFinancialRecords,
  useFinancialStatement,
  usePayFinancialRecord,
  useFinancialStats,
  useUpdateFinancialRecord,
} from "@/features/finance";
import { uploadAttachment } from "@/shared/storage/api/upload";
import { useAuth } from "@/shared/auth";
import { PortalDropdown } from "@/shared/ui";
import { cn, formatPrice } from "@/shared/lib/utils";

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

function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
}

function formatAttachmentSize(fileSize: number | null | undefined) {
  if (!fileSize) return "附件";
  return `${Math.max(1, Math.round(fileSize / 1024))} KB`;
}

function escapeHtml(value: string) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function downloadStatementCsv(statement: FinancialStatement) {
  const csv = [
    [
      "日期",
      "单号",
      "类型",
      "分类",
      "金额",
      "未结清金额",
      "状态",
      "资金账户",
      "支付方式",
      "关联单据",
      "备注",
    ].join(","),
    ...statement.items.map((item) =>
      [
        formatDate(item.occurred_at),
        item.record_no,
        item.entry_type,
        item.category,
        item.amount,
        item.unsettled_amount,
        item.status,
        item.account_name ?? "",
        item.payment_method ?? "",
        item.related_order_type === "无"
          ? ""
          : `${item.related_order_type} ${item.related_order_no ?? ""}`.trim(),
        (item.remark ?? "").replaceAll(",", "，"),
      ].join(",")
    ),
  ].join("\n");
  const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `statement-${statement.counterparty_name}-${statement.generated_at.slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

function printStatement(statement: FinancialStatement) {
  const popup = window.open("", "_blank", "noopener,noreferrer,width=1080,height=760");
  if (!popup) return;

  const rowsHtml = statement.items
    .map(
      (item) => `
        <tr>
          <td>${escapeHtml(formatDate(item.occurred_at))}</td>
          <td>${escapeHtml(item.record_no)}</td>
          <td>${escapeHtml(item.entry_type)}</td>
          <td>${escapeHtml(item.category)}</td>
          <td class="num">${escapeHtml(item.amount)}</td>
          <td class="num">${escapeHtml(item.unsettled_amount)}</td>
          <td>${escapeHtml(item.status)}</td>
          <td>${escapeHtml(item.account_name ?? "—")}</td>
          <td>${escapeHtml(
            item.related_order_type === "无"
              ? "—"
              : `${item.related_order_type} ${item.related_order_no ?? ""}`.trim()
          )}</td>
        </tr>
      `
    )
    .join("");

  popup.document.write(`
    <html>
      <head>
        <meta charset="utf-8" />
        <title>对账结算单</title>
        <style>
          body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #111827; padding: 32px; }
          h1 { font-size: 24px; margin: 0 0 8px; }
          .meta { color: #4b5563; font-size: 13px; margin-bottom: 20px; line-height: 1.7; }
          .grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 20px; }
          .card { border: 1px solid #e5e7eb; border-radius: 14px; padding: 14px; }
          .label { color: #6b7280; font-size: 12px; }
          .value { margin-top: 8px; font-size: 20px; font-weight: 600; }
          table { width: 100%; border-collapse: collapse; font-size: 12px; }
          th, td { border: 1px solid #e5e7eb; padding: 10px 8px; text-align: left; }
          th { background: #f9fafb; color: #6b7280; }
          .num { text-align: right; }
        </style>
      </head>
      <body>
        <h1>${escapeHtml(statement.company_name)} 对账结算单</h1>
        <div class="meta">
          往来单位：${escapeHtml(statement.counterparty_name)}<br/>
          期间：${escapeHtml(formatDate(statement.start_date))} 至 ${escapeHtml(formatDate(statement.end_date))}<br/>
          生成时间：${escapeHtml(formatDateTime(statement.generated_at))}
        </div>
        <div class="grid">
          <div class="card"><div class="label">期初未结清</div><div class="value">${escapeHtml(statement.summary.opening_balance)}</div></div>
          <div class="card"><div class="label">本期收入</div><div class="value">${escapeHtml(statement.summary.period_income)}</div></div>
          <div class="card"><div class="label">本期支出</div><div class="value">${escapeHtml(statement.summary.period_expense)}</div></div>
          <div class="card"><div class="label">期末未结清</div><div class="value">${escapeHtml(statement.summary.closing_balance)}</div></div>
        </div>
        <table>
          <thead>
            <tr>
              <th>日期</th>
              <th>单号</th>
              <th>类型</th>
              <th>分类</th>
              <th>金额</th>
              <th>未结清金额</th>
              <th>状态</th>
              <th>资金账户</th>
              <th>关联单据</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </body>
    </html>
  `);
  popup.document.close();
  popup.focus();
  popup.print();
}

function downloadAgingCsv(report: FinancialAging) {
  const csv = [
    ["往来单位", "方向", "0-30天", "31-60天", "61-90天", "90+天", "合计", "单据数", "最长账龄", "最近单据日期"].join(","),
    ...report.items.map((item) =>
      [
        item.counterparty_name.replaceAll(",", "，"),
        item.entry_type === "收入" ? "应收" : "应付",
        item.current_amount,
        item.days_31_60_amount,
        item.days_61_90_amount,
        item.days_91_plus_amount,
        item.total_amount,
        item.record_count,
        item.oldest_days,
        formatDate(item.latest_occurred_at),
      ].join(",")
    ),
  ].join("\n");
  const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `aging-${report.counterparty_name ?? "all"}-${report.generated_at.slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

function printAging(report: FinancialAging) {
  const popup = window.open("", "_blank", "noopener,noreferrer,width=1180,height=820");
  if (!popup) return;

  const rowsHtml = report.items
    .map(
      (item) => `
        <tr>
          <td>${escapeHtml(item.counterparty_name)}</td>
          <td>${escapeHtml(item.entry_type === "收入" ? "应收" : "应付")}</td>
          <td class="num">${escapeHtml(item.current_amount)}</td>
          <td class="num">${escapeHtml(item.days_31_60_amount)}</td>
          <td class="num">${escapeHtml(item.days_61_90_amount)}</td>
          <td class="num">${escapeHtml(item.days_91_plus_amount)}</td>
          <td class="num">${escapeHtml(item.total_amount)}</td>
          <td class="num">${escapeHtml(String(item.record_count))}</td>
          <td class="num">${escapeHtml(`${item.oldest_days} 天`)}</td>
          <td>${escapeHtml(formatDate(item.latest_occurred_at))}</td>
        </tr>
      `
    )
    .join("");
  const bucketHtml = report.buckets
    .map(
      (bucket) => `
        <div class="card"><div class="label">${escapeHtml(bucket.label)}</div><div class="value">${escapeHtml(bucket.total_amount)}</div></div>
      `
    )
    .join("");

  popup.document.write(`
    <html>
      <head>
        <meta charset="utf-8" />
        <title>应收应付账龄</title>
        <style>
          body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #111827; padding: 32px; }
          h1 { font-size: 24px; margin: 0 0 8px; }
          .meta { color: #4b5563; font-size: 13px; margin-bottom: 20px; line-height: 1.7; }
          .grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 20px; }
          .card { border: 1px solid #e5e7eb; border-radius: 14px; padding: 14px; }
          .label { color: #6b7280; font-size: 12px; }
          .value { margin-top: 8px; font-size: 20px; font-weight: 600; }
          table { width: 100%; border-collapse: collapse; font-size: 12px; }
          th, td { border: 1px solid #e5e7eb; padding: 10px 8px; text-align: left; }
          th { background: #f9fafb; color: #6b7280; }
          .num { text-align: right; }
        </style>
      </head>
      <body>
        <h1>${escapeHtml(report.company_name)} 应收应付账龄</h1>
        <div class="meta">
          截止日期：${escapeHtml(formatDate(report.as_of_date))}<br/>
          范围：${escapeHtml(report.counterparty_name ?? "全部往来单位")} / ${escapeHtml(
            report.entry_type === "全部" ? "全部方向" : report.entry_type === "收入" ? "应收" : "应付"
          )}<br/>
          生成时间：${escapeHtml(formatDateTime(report.generated_at))}
        </div>
        <div class="grid">
          <div class="card"><div class="label">未结清总额</div><div class="value">${escapeHtml(report.summary.total_amount)}</div></div>
          <div class="card"><div class="label">往来单位数</div><div class="value">${escapeHtml(String(report.summary.total_counterparties))}</div></div>
          <div class="card"><div class="label">未结清单据</div><div class="value">${escapeHtml(String(report.summary.total_records))}</div></div>
          <div class="card"><div class="label">最长账龄</div><div class="value">${escapeHtml(`${report.summary.max_aging_days} 天`)}</div></div>
        </div>
        <div class="grid">${bucketHtml}</div>
        <table>
          <thead>
            <tr>
              <th>往来单位</th>
              <th>方向</th>
              <th>0-30天</th>
              <th>31-60天</th>
              <th>61-90天</th>
              <th>90+天</th>
              <th>合计</th>
              <th>单据数</th>
              <th>最长账龄</th>
              <th>最近单据日期</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </body>
    </html>
  `);
  popup.document.close();
  popup.focus();
  popup.print();
}

const DEFAULT_FILTERS: FinancialFilters = {
  entry_type: "全部",
  category: "全部",
  status: "全部",
  counterparty_name: "全部",
  search: "",
  start_date: firstDayOfMonthString(),
  end_date: todayString(),
};

type DialogState =
  | { open: false; record: null }
  | { open: true; record: FinancialRecord | null };

type PaymentDialogState =
  | { open: false; record: null }
  | { open: true; record: FinancialRecord };

export default function FinancePage() {
  const { user } = useAuth();
  const [filters, setFilters] = useState<FinancialFilters>(DEFAULT_FILTERS);
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);
  const [agingDialogOpen, setAgingDialogOpen] = useState(false);
  const [statementDialogOpen, setStatementDialogOpen] = useState(false);
  const [dialog, setDialog] = useState<DialogState>({ open: false, record: null });
  const [paymentDialog, setPaymentDialog] = useState<PaymentDialogState>({
    open: false,
    record: null,
  });

  const { data: stats } = useFinancialStats();
  const { data: meta } = useFinancialMeta();
  const { data: listData, isLoading } = useFinancialRecords({
    ...filters,
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE,
  });
  const createMutation = useCreateFinancialRecord();
  const updateMutation = useUpdateFinancialRecord();
  const payMutation = usePayFinancialRecord();
  const deleteMutation = useDeleteFinancialRecord();

  const rows = listData?.items ?? [];
  const total = listData?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const categoryOptions = useMemo(() => {
    if (!meta) return ["全部"];
    if (filters.entry_type === "收入") return ["全部", ...meta.income_categories];
    if (filters.entry_type === "支出") return ["全部", ...meta.expense_categories];
    return ["全部", ...meta.income_categories, ...meta.expense_categories];
  }, [filters.entry_type, meta]);

  function updateFilters(partial: Partial<FinancialFilters>) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  function handleSearch() {
    updateFilters({ search: searchInput.trim() });
  }

  function handleReset() {
    setSearchInput("");
    setFilters(DEFAULT_FILTERS);
    setPage(0);
  }

  async function handleSubmit(payload: FinancialRecordPayload) {
    if (dialog.record) {
      await updateMutation.mutateAsync({ id: dialog.record.id, payload });
    } else {
      await createMutation.mutateAsync(payload);
    }
    setDialog({ open: false, record: null });
  }

  async function handleDelete(record: FinancialRecord) {
    if (!window.confirm(`确认删除收支记录 ${record.record_no} 吗？`)) return;
    await deleteMutation.mutateAsync(record.id);
  }

  async function handlePaymentSubmit(record: FinancialRecord, payload: FinancialPaymentPayload) {
    await payMutation.mutateAsync({
      id: record.id,
      payload,
    });
    setPaymentDialog({ open: false, record: null });
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header */}
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <p className="label-caps mb-2.5">Finance · 经营收支</p>
          <h1 className="text-4xl tracking-tight">收支账本</h1>
          <p className="mt-2 max-w-xl text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            登记每一笔经营往来，看清收入、支出与结清节奏。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setAgingDialogOpen(true)}
            className="btn-outline"
          >
            <Clock3 size={13} />
            应收应付账龄
          </button>
          <button
            onClick={() => setStatementDialogOpen(true)}
            className="btn-outline"
          >
            <FileDown size={13} />
            对账结算单
          </button>
          <button
            onClick={() => setDialog({ open: true, record: null })}
            className="btn-ink"
          >
            <Plus size={14} />
            新增收支
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          {/* Stat strip */}
          <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={TrendingUp} label="本月收入" value={formatPrice(Number(stats?.month_income ?? 0))} tone="success" />
            <StatCard icon={TrendingDown} label="本月支出" value={formatPrice(Number(stats?.month_expense ?? 0))} tone="danger" />
            <StatCard icon={Wallet} label="本月净额" value={formatPrice(Number(stats?.month_net ?? 0))} tone="ink" />
            <StatCard icon={Clock3} label="未结清金额" value={formatPrice(Number(stats?.unsettled_amount ?? 0))} tone="warning" />
          </section>

          {/* Filter bar */}
          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="收支类型">
                <PortalDropdown
                  value={filters.entry_type}
                  onChange={(value) =>
                    updateFilters({
                      entry_type: value,
                      category: "全部",
                    })
                  }
                  options={["全部", "收入", "支出"].map((item) => ({ value: item, label: item }))}
                  className="h-9 rounded-md"
                />
              </FilterField>
              <FilterField label="分类">
                <PortalDropdown
                  value={filters.category}
                  onChange={(value) => updateFilters({ category: value })}
                  options={categoryOptions.map((item) => ({ value: item, label: item }))}
                  className="h-9 rounded-md"
                />
              </FilterField>
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "已结清", "未结清"].map((item) => ({ value: item, label: item }))}
                  className="h-9 rounded-md"
                />
              </FilterField>
              <FilterField label="往来单位">
                <PortalDropdown
                  value={filters.counterparty_name}
                  onChange={(value) => updateFilters({ counterparty_name: value })}
                  options={[
                    { value: "全部", label: "全部" },
                    ...(meta?.counterparties ?? []).map((item) => ({ value: item.name, label: item.name })),
                  ]}
                  className="h-9 rounded-md"
                />
              </FilterField>
              <FilterField label="开始日期">
                <input
                  type="date"
                  value={filters.start_date}
                  onChange={(e) => updateFilters({ start_date: e.target.value })}
                  className="input-ink font-mono"
                />
              </FilterField>
              <FilterField label="结束日期">
                <input
                  type="date"
                  value={filters.end_date}
                  onChange={(e) => updateFilters({ end_date: e.target.value })}
                  className="input-ink font-mono"
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-subtle)" }}
                  />
                  <input
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder="单号 / 往来单位 / 账户 / 备注"
                    className="input-ink w-60 pl-8"
                  />
                </div>
              </FilterField>
              <div className="ml-auto flex items-center gap-2 self-end">
                <button onClick={handleReset} className="btn-outline">
                  重置
                </button>
                <button onClick={handleSearch} className="btn-ink">
                  <Search size={13} />
                  搜索
                </button>
              </div>
            </div>
          </section>

          {/* Table */}
          <section className="card-flat overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1460px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <TH>单号</TH>
                    <TH>类型</TH>
                    <TH>分类</TH>
                    <TH>往来单位</TH>
                    <TH>资金账户</TH>
                    <TH align="right">未结清金额</TH>
                    <TH>状态</TH>
                    <TH>关联单据</TH>
                    <TH>经办人</TH>
                    <TH>日期</TH>
                    <TH>凭证</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={12} className="px-4 py-20 text-center">
                        <Loader2
                          size={18}
                          className="mx-auto animate-spin"
                          style={{ color: "var(--color-ink-subtle)" }}
                        />
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td
                        colSpan={12}
                        className="px-4 py-20 text-center text-[13px]"
                        style={{ color: "var(--color-ink-subtle)" }}
                      >
                        暂无收支记录
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr
                        key={row.id}
                        className="transition-colors"
                        style={{ borderTop: "1px solid var(--color-hairline)" }}
                        onMouseEnter={(e) => {
                          e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.backgroundColor = "";
                        }}
                      >
                        <TD mono>
                          <span style={{ color: "var(--color-ink)", fontWeight: 500 }}>
                            {row.record_no}
                          </span>
                        </TD>
                        <TD>
                          <span
                            className={
                              row.entry_type === "收入" ? "pill pill-success" : "pill pill-danger"
                            }
                          >
                            {row.entry_type}
                          </span>
                        </TD>
                        <TD muted>{row.category}</TD>
                        <TD muted>{row.counterparty_name || "—"}</TD>
                        <TD muted>{row.account_name || "—"}</TD>
                        <TD align="right" mono>
                          <span style={{ color: "var(--color-ink)", fontWeight: 500 }}>
                            {formatPrice(Number(row.unsettled_amount))}
                          </span>
                        </TD>
                        <TD>
                          <span
                            className={
                              row.status === "已结清" ? "pill pill-success" : "pill pill-warning"
                            }
                          >
                            <span className="dot" />
                            {row.status}
                          </span>
                        </TD>
                        <TD muted>
                          {row.related_order_type === "无"
                            ? "—"
                            : `${row.related_order_type} ${row.related_order_no ?? ""}`.trim()}
                        </TD>
                        <TD muted>{row.handler_name || "—"}</TD>
                        <TD muted mono>
                          {formatDateTime(row.occurred_at)}
                        </TD>
                        <TD>
                          <span className="pill">
                            <Paperclip size={10} />
                            <span className="font-mono">{row.attachments.length}</span>
                          </span>
                        </TD>
                        <TD align="right">
                          <div className="flex justify-end gap-2">
                            {row.entry_type === "支出" ? (
                              <button
                                onClick={() => setPaymentDialog({ open: true, record: row })}
                                className="btn-ghost h-7 px-2 text-[12px]"
                                style={{ color: "var(--color-accent-pressed)" }}
                              >
                                去付款
                              </button>
                            ) : null}
                            <button
                              onClick={() => setDialog({ open: true, record: row })}
                              className="btn-ghost h-7 w-7 p-0"
                              aria-label="编辑"
                            >
                              <Pencil size={13} />
                            </button>
                            <button
                              onClick={() => void handleDelete(row)}
                              disabled={deleteMutation.isPending}
                              className="btn-ghost h-7 w-7 p-0 disabled:opacity-50"
                              style={{ color: "var(--color-danger)" }}
                              aria-label="删除"
                            >
                              <Trash2 size={13} />
                            </button>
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
                style={{
                  borderTop: "1px solid var(--color-hairline)",
                  color: "var(--color-ink-muted)",
                }}
              >
                <span>
                  显示 <span className="font-mono">{page * PAGE_SIZE + 1}</span>
                  <span className="mx-1" style={{ color: "var(--color-ink-faint)" }}>
                    –
                  </span>
                  <span className="font-mono">{Math.min((page + 1) * PAGE_SIZE, total)}</span>
                  <span className="mx-1.5" style={{ color: "var(--color-ink-faint)" }}>
                    ·
                  </span>
                  共 <span className="font-mono">{total}</span> 条
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((prev) => Math.max(0, prev - 1))}
                    disabled={page === 0}
                    className="btn-outline h-7 px-3 text-[12px] disabled:opacity-40"
                  >
                    上一页
                  </button>
                  <span className="font-mono">
                    {page + 1} / {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((prev) => Math.min(totalPages - 1, prev + 1))}
                    disabled={page >= totalPages - 1}
                    className="btn-outline h-7 px-3 text-[12px] disabled:opacity-40"
                  >
                    下一页
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>
      </div>

      <FinancialRecordDialog
        open={dialog.open}
        record={dialog.record}
        meta={meta}
        defaultHandler={user?.real_name ?? ""}
        busy={createMutation.isPending || updateMutation.isPending}
        onClose={() => setDialog({ open: false, record: null })}
        onSubmit={handleSubmit}
      />
      <AgingDialog
        open={agingDialogOpen}
        meta={meta}
        onClose={() => setAgingDialogOpen(false)}
      />
      <PaymentDialog
        open={paymentDialog.open}
        record={paymentDialog.record}
        meta={meta}
        busy={payMutation.isPending}
        onClose={() => setPaymentDialog({ open: false, record: null })}
        onSubmit={handlePaymentSubmit}
      />
      <StatementDialog
        open={statementDialogOpen}
        meta={meta}
        onClose={() => setStatementDialogOpen(false)}
      />
    </div>
  );
}

function FinancialRecordDialog({
  open,
  record,
  meta,
  defaultHandler,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  record: FinancialRecord | null;
  meta: FinancialMeta | undefined;
  defaultHandler: string;
  busy: boolean;
  onClose: () => void;
  onSubmit: (payload: FinancialRecordPayload) => Promise<void>;
}) {
  const [entryType, setEntryType] = useState<FinancialEntryType>("收入");
  const [category, setCategory] = useState("");
  const [amount, setAmount] = useState("");
  const [occurredDate, setOccurredDate] = useState(todayString());
  const [accountId, setAccountId] = useState("");
  const [counterpartyId, setCounterpartyId] = useState("");
  const [counterpartyName, setCounterpartyName] = useState("");
  const [handlerName, setHandlerName] = useState("");
  const [status, setStatus] = useState<FinancialRecordStatus>("已结清");
  const [relatedOrderType, setRelatedOrderType] = useState<RelatedOrderType>("无");
  const [relatedOrderId, setRelatedOrderId] = useState("");
  const [remark, setRemark] = useState("");
  const [attachments, setAttachments] = useState<FinancialAttachment[]>([]);

  const categoryOptions = useMemo(
    () =>
      entryType === "收入"
        ? meta?.income_categories ?? []
        : meta?.expense_categories ?? [],
    [entryType, meta]
  );
  const relatedOrderOptionsQuery = useFinancialRelatedOrderOptions(
    relatedOrderType,
    open && relatedOrderType !== "无"
  );
  const relatedOrderOptions = relatedOrderOptionsQuery.data ?? [];
  const isLockedPurchaseOrderRecord = Boolean(
    record?.related_order_type === "采购下单" && record.related_order_id
  );

  useEffect(() => {
    if (!open) return;
    if (record) {
      setEntryType(record.entry_type);
      setCategory(record.category);
      setAmount(record.amount);
      setOccurredDate(record.occurred_at.slice(0, 10));
      setAccountId(record.account_id ?? "");
      setCounterpartyId(record.counterparty_id ?? "");
      setCounterpartyName(record.counterparty_name ?? "");
      setHandlerName(record.handler_name ?? defaultHandler);
      setStatus(record.status);
      setRelatedOrderType(record.related_order_type);
      setRelatedOrderId(record.related_order_id ?? "");
      setRemark(record.remark ?? "");
      setAttachments(record.attachments ?? []);
      return;
    }
    const nextType: FinancialEntryType = "收入";
    setEntryType(nextType);
    setCategory(meta?.income_categories[0] ?? "");
    setAmount("");
    setOccurredDate(todayString());
    setAccountId("");
    setCounterpartyId("");
    setCounterpartyName("");
    setHandlerName(defaultHandler);
    setStatus("已结清");
    setRelatedOrderType("无");
    setRelatedOrderId("");
    setRemark("");
    setAttachments([]);
  }, [open, record, meta, defaultHandler]);

  useEffect(() => {
    if (!open) return;
    if (categoryOptions.length === 0) {
      setCategory("");
      return;
    }
    if (!categoryOptions.includes(category)) {
      setCategory(categoryOptions[0]);
    }
  }, [category, categoryOptions, open]);

  if (!open) return null;

  async function handleSubmit() {
    const normalizedAmount = Number(amount);
    if (!category.trim()) return;
    if (!Number.isFinite(normalizedAmount) || normalizedAmount <= 0) return;
    await onSubmit({
      entry_type: isLockedPurchaseOrderRecord ? record!.entry_type : entryType,
      category: isLockedPurchaseOrderRecord ? record!.category : category.trim(),
      amount: normalizedAmount,
      occurred_at: new Date(`${occurredDate}T09:00:00`).toISOString(),
      account_id: isLockedPurchaseOrderRecord ? record!.account_id || undefined : accountId || undefined,
      counterparty_id: isLockedPurchaseOrderRecord ? record!.counterparty_id || undefined : counterpartyId || undefined,
      counterparty_name: isLockedPurchaseOrderRecord ? record!.counterparty_name || undefined : counterpartyName || undefined,
      handler_name: handlerName.trim() || undefined,
      payment_method: record?.payment_method || undefined,
      status,
      related_order_type: isLockedPurchaseOrderRecord ? record!.related_order_type : relatedOrderType,
      related_order_id:
        isLockedPurchaseOrderRecord
          ? record!.related_order_id || undefined
          : relatedOrderType === "无"
            ? undefined
            : relatedOrderId || undefined,
      remark: remark.trim() || undefined,
      attachments,
    });
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden card-editorial animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between px-7 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <p className="label-caps mb-1">{record ? "Edit · 编辑" : "Create · 新增"}</p>
            <h3 className="text-[19px] font-medium tracking-tight">
              {record ? "编辑收支记录" : "新增收支记录"}
            </h3>
            <p className="mt-1.5 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
              登记经营过程中的收入、支出与结清状态。
            </p>
            {isLockedPurchaseOrderRecord ? (
              <p
                className="mt-2 text-[11px]"
                style={{ color: "var(--color-warning)" }}
              >
                该记录由采购下单自动关联生成，收支类型、分类、往来单位和关联单据已锁定。
              </p>
            ) : null}
          </div>
          <button
            onClick={onClose}
            aria-label="关闭"
            className="btn-ghost h-8 w-8 p-0 rounded-full"
          >
            <X size={16} />
          </button>
        </div>

        <div className="overflow-auto px-6 py-5">
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="收支类型">
              <PortalDropdown
                value={entryType}
                onChange={(value) => setEntryType(value as FinancialEntryType)}
                options={[
                  { value: "收入", label: "收入" },
                  { value: "支出", label: "支出" },
                ]}
                disabled={isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="收支分类">
              <PortalDropdown
                value={category}
                onChange={setCategory}
                options={categoryOptions.map((item) => ({ value: item, label: item }))}
                disabled={isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="日期">
              <input
                type="date"
                value={occurredDate}
                onChange={(e) => setOccurredDate(e.target.value)}
                className="input-ink w-full"
                disabled={isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="金额">
              <input
                type="number"
                min="0"
                step="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="input-ink w-full"
                disabled={isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="资金账户">
              <PortalDropdown
                value={accountId}
                onChange={setAccountId}
                options={[
                  { value: "", label: "不选择" },
                  ...(meta?.accounts ?? []).map((item) => ({
                    value: item.id,
                    label: `${item.name} · ${item.account_type}`,
                  })),
                ]}
                disabled={isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="往来单位">
              <PortalDropdown
                value={counterpartyId}
                onChange={(value) => {
                  setCounterpartyId(value);
                  const selected = meta?.counterparties.find((item) => item.id === value);
                  setCounterpartyName(selected?.name ?? "");
                }}
                options={[
                  { value: "", label: "不选择" },
                  ...(meta?.counterparties ?? []).map((item) => ({
                    value: item.id,
                    label: item.name,
                  })),
                ]}
                disabled={isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="结清状态">
              <PortalDropdown
                value={status}
                onChange={(value) => setStatus(value as FinancialRecordStatus)}
                options={(meta?.statuses ?? ["已结清", "未结清"]).map((item) => ({
                  value: item,
                  label: item,
                }))}
                disabled={isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="经办人">
              <input
                value={handlerName}
                readOnly
                disabled
                className="input-ink w-full"
              />
            </Field>
            <Field label="关联单据类型">
              <PortalDropdown
                value={relatedOrderType}
                onChange={(value) => {
                  setRelatedOrderType(value as RelatedOrderType);
                  setRelatedOrderId("");
                }}
                options={[
                  { value: "无", label: "无" },
                  { value: "入库单", label: "入库单" },
                  { value: "出库单", label: "出库单" },
                  { value: "采购下单", label: "采购下单" },
                ]}
                disabled={isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="关联单据">
              <PortalDropdown
                value={relatedOrderId}
                onChange={(value) => {
                  setRelatedOrderId(value);
                  const selected = relatedOrderOptions.find((item) => item.id === value);
                  if (!selected) return;
                  setAmount(selected.amount);
                  if (selected.counterparty_name) {
                    setCounterpartyName(selected.counterparty_name);
                    const matched = meta?.counterparties.find(
                      (item) => item.name === selected.counterparty_name
                    );
                    setCounterpartyId(matched?.id ?? "");
                  }
                }}
                options={[
                  {
                    value: "",
                    label:
                      relatedOrderType === "无"
                        ? "无需关联"
                        : relatedOrderOptionsQuery.isLoading
                          ? "关联单据加载中"
                          : "选择关联单据",
                  },
                  ...relatedOrderOptions.map((item) => ({
                    value: item.id,
                    label: `${item.order_no} · ${item.counterparty_name ?? "未填往来单位"}`,
                  })),
                ]}
                disabled={relatedOrderType === "无" || isLockedPurchaseOrderRecord}
              />
            </Field>
            <Field label="备注">
              <textarea
                value={remark}
                onChange={(e) => setRemark(e.target.value)}
                rows={4}
                className="input-ink w-full min-h-[112px] py-2.5"
              />
            </Field>
          </div>

          <div className="mt-5">
            <AttachmentPanel
              label="凭证附件"
              helperText="图片、PDF、结算凭证等都会正式留档到这条收支记录。"
              attachments={attachments}
              onChange={setAttachments}
              disabled={busy}
            />
          </div>
        </div>

        <div
          className="flex justify-end gap-2 px-7 py-4"
          style={{ borderTop: "1px solid var(--color-hairline)" }}
        >
          <button onClick={onClose} className="btn-outline">
            取消
          </button>
          <button
            onClick={() => void handleSubmit()}
            disabled={busy}
            className="btn-ink disabled:opacity-60"
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : null}
            保存
          </button>
        </div>
      </div>
    </div>
  );
}

function PaymentDialog({
  open,
  record,
  meta,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  record: FinancialRecord | null;
  meta: FinancialMeta | undefined;
  busy: boolean;
  onClose: () => void;
  onSubmit: (record: FinancialRecord, payload: FinancialPaymentPayload) => Promise<void>;
}) {
  const paymentMethodOptions = useMemo(() => meta?.payment_methods ?? [], [meta?.payment_methods]);
  const [paymentMethod, setPaymentMethod] = useState("");
  const [paymentAmount, setPaymentAmount] = useState("");
  const [accountId, setAccountId] = useState("");
  const [attachments, setAttachments] = useState<FinancialAttachment[]>([]);

  useEffect(() => {
    if (!open || !record) return;
    const matchedMethod = paymentMethodOptions.find((item) => item === record.payment_method);
    setPaymentMethod(matchedMethod ?? paymentMethodOptions[0] ?? "");
    setPaymentAmount(record.amount);
    setAccountId(record.account_id ?? "");
    setAttachments(record.attachments ?? []);
  }, [open, paymentMethodOptions, record]);

  if (!open || !record) return null;

  const referenceAmount = Number(record.reference_amount ?? record.amount ?? 0);
  const unsettledAmount = Number(record.unsettled_amount ?? 0);
  const normalizedPaymentAmount = Number(paymentAmount);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden card-editorial animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between px-7 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <p className="label-caps mb-1">Payment · 付款</p>
            <h3 className="text-[19px] font-medium tracking-tight">付款登记</h3>
            <p className="mt-1.5 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
              补充付款方式并登记实际付款金额，系统按付款金额自动判断是否已结清。
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="关闭"
            className="btn-ghost h-8 w-8 p-0 rounded-full"
          >
            <X size={16} />
          </button>
        </div>

        <div className="overflow-auto px-6 py-5">
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="收支单号">
              <div
                className="flex h-10 items-center px-3 font-mono text-[13px]"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                  color: "var(--color-ink)",
                }}
              >
                {record.record_no}
              </div>
            </Field>
            <Field label="应付总额">
              <div
                className="flex h-10 items-center px-3 font-mono tabular-nums text-[13px]"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                  color: "var(--color-ink)",
                  fontWeight: 500,
                }}
              >
                {formatPrice(referenceAmount)}
              </div>
            </Field>
            <Field label="当前未结清">
              <div
                className="flex h-10 items-center px-3 font-mono tabular-nums text-[13px]"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-warning)",
                  backgroundColor: "var(--color-warning-wash)",
                  color: "var(--color-warning)",
                  fontWeight: 500,
                }}
              >
                {formatPrice(unsettledAmount)}
              </div>
            </Field>
            <Field label="往来单位">
              <div
                className="flex h-10 items-center px-3 text-[13px]"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                  color: "var(--color-ink)",
                }}
              >
                {record.counterparty_name || "—"}
              </div>
            </Field>
            <Field label="关联单据">
              <div
                className="flex h-10 items-center px-3 text-[13px]"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                  color: "var(--color-ink)",
                }}
              >
                {record.related_order_type === "无"
                  ? "—"
                  : `${record.related_order_type} ${record.related_order_no ?? ""}`.trim()}
              </div>
            </Field>
            <Field label="支付方式">
              <PortalDropdown
                value={paymentMethod}
                onChange={setPaymentMethod}
                options={paymentMethodOptions.map((item) => ({ value: item, label: item }))}
              />
            </Field>
            <Field label="付款账户">
              <PortalDropdown
                value={accountId}
                onChange={setAccountId}
                options={[
                  { value: "", label: "暂不绑定账户" },
                  ...(meta?.accounts ?? []).map((item) => ({
                    value: item.id,
                    label: `${item.name} · ${item.account_type}`,
                  })),
                ]}
              />
            </Field>
            <Field label="累计实付金额">
              <div className="space-y-2">
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={paymentAmount}
                  onChange={(e) => setPaymentAmount(e.target.value)}
                  className="input-ink w-full"
                />
                <p className="text-[11px]" style={{ color: "var(--color-ink-muted)" }}>
                  这里填的是累计已付款金额，不是本次增量付款。
                </p>
              </div>
            </Field>
          </div>

          <div className="mt-5">
            <AttachmentPanel
              label="付款凭证"
              helperText="付款截图、回单或 PDF 凭证会直接归档到当前收支记录。"
              attachments={attachments}
              onChange={setAttachments}
              disabled={busy}
            />
          </div>
        </div>

        <div
          className="flex justify-end gap-2 px-7 py-4"
          style={{ borderTop: "1px solid var(--color-hairline)" }}
        >
          <button onClick={onClose} className="btn-outline">
            取消
          </button>
          <button
            onClick={() =>
              void onSubmit(record, {
                amount: Number(paymentAmount),
                payment_method: paymentMethod,
                account_id: accountId || undefined,
                attachments,
              })
            }
            disabled={busy || !Number.isFinite(normalizedPaymentAmount) || normalizedPaymentAmount < 0}
            className="btn-ink disabled:opacity-60"
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : null}
            确认付款
          </button>
        </div>
      </div>
    </div>
  );
}

function AttachmentPanel({
  label,
  helperText,
  attachments,
  onChange,
  disabled,
}: {
  label: string;
  helperText: string;
  attachments: FinancialAttachment[];
  onChange: (attachments: FinancialAttachment[]) => void;
  disabled?: boolean;
}) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);

  async function uploadAttachments(files: File[]) {
    if (files.length === 0) return;
    try {
      setUploading(true);
      const uploaded: FinancialAttachment[] = [];
      for (const file of files) {
        const { object_key, access_url } = await uploadAttachment(file, "financial_attachment");
        uploaded.push({
          object_key,
          access_url,
          file_name: file.name,
          content_type: file.type || "application/octet-stream",
          file_size: file.size,
        });
      }
      onChange([...attachments, ...uploaded]);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "附件上传失败");
    } finally {
      setUploading(false);
      setDragActive(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  function removeAttachment(objectKey: string) {
    onChange(attachments.filter((item) => item.object_key !== objectKey));
  }

  return (
    <Field label={label}>
      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="hidden"
        onChange={(e) => void uploadAttachments(Array.from(e.target.files ?? []))}
      />
      <div
        className="p-4 transition-colors"
        style={{
          borderRadius: "var(--radius-lg)",
          border: `1px dashed ${dragActive ? "var(--color-accent)" : "var(--color-hairline-strong)"}`,
          backgroundColor: dragActive ? "var(--color-accent-wash)" : "var(--color-surface-muted)",
        }}
        onDragOver={(e) => {
          if (disabled || uploading) return;
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={(e) => {
          if (disabled) return;
          if (e.currentTarget.contains(e.relatedTarget as Node | null)) return;
          setDragActive(false);
        }}
        onDrop={(e) => {
          if (disabled || uploading) return;
          e.preventDefault();
          void uploadAttachments(Array.from(e.dataTransfer.files ?? []));
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-[13px]" style={{ color: "var(--color-ink)", fontWeight: 500 }}>
              {label}
            </p>
            <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
              {helperText}
            </p>
          </div>
          <button
            type="button"
            disabled={disabled || uploading}
            onClick={() => fileInputRef.current?.click()}
            className="btn-outline disabled:cursor-not-allowed disabled:opacity-60"
          >
            {uploading ? (
              <>
                <Loader2 size={13} className="animate-spin" />
                上传中
              </>
            ) : (
              <>
                <Paperclip size={13} />
                选择文件
              </>
            )}
          </button>
        </div>

        {attachments.length > 0 ? (
          <div className="mt-4 space-y-2">
            {attachments.map((attachment) => (
              <div
                key={attachment.object_key}
                className="flex items-center justify-between gap-3 px-3 py-2.5"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "hsl(0 0% 100%)",
                }}
              >
                <div className="min-w-0 flex items-center gap-2.5">
                  <Paperclip size={12} style={{ color: "var(--color-ink-subtle)" }} />
                  <div className="min-w-0">
                    <a
                      href={attachment.access_url}
                      target="_blank"
                      rel="noreferrer"
                      className="truncate block text-[13px] hover:underline"
                      style={{ color: "var(--color-ink)", fontWeight: 500 }}
                    >
                      {attachment.file_name}
                    </a>
                    <p className="text-[11px] font-mono" style={{ color: "var(--color-ink-faint)" }}>
                      {formatAttachmentSize(attachment.file_size)}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  disabled={disabled || uploading}
                  onClick={() => removeAttachment(attachment.object_key)}
                  className="btn-ghost h-7 px-2 text-[11px] disabled:opacity-60"
                  style={{ color: "var(--color-danger)" }}
                >
                  删除
                </button>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </Field>
  );
}

function AgingDialog({
  open,
  meta,
  onClose,
}: {
  open: boolean;
  meta: FinancialMeta | undefined;
  onClose: () => void;
}) {
  const [entryType, setEntryType] = useState<FinancialAgingEntryType>("全部");
  const [counterpartyName, setCounterpartyName] = useState("");
  const [asOfDate, setAsOfDate] = useState(todayString());
  const [submittedParams, setSubmittedParams] = useState<{
    entry_type: FinancialAgingEntryType;
    counterparty_name?: string;
    as_of_date?: string;
  } | null>(null);

  const agingQuery = useFinancialAging(submittedParams, open);
  const aging = agingQuery.data;

  useEffect(() => {
    if (!open) return;
    setEntryType("全部");
    setCounterpartyName("");
    setAsOfDate(todayString());
    setSubmittedParams(null);
  }, [open]);

  if (!open) return null;

  function handleGenerate() {
    setSubmittedParams({
      entry_type: entryType,
      counterparty_name: counterpartyName.trim() || undefined,
      as_of_date: asOfDate || undefined,
    });
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden card-editorial animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between px-7 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <p className="label-caps mb-1">Aging · 账龄分析</p>
            <h3 className="text-[19px] font-medium tracking-tight">应收应付账龄</h3>
            <p className="mt-1.5 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
              按截止日期查看未结清账龄分布，快速判断哪些客户或供应商需要优先跟进。
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="关闭账龄弹窗"
            className="btn-ghost h-8 w-8 p-0 rounded-full"
          >
            <X size={16} />
          </button>
        </div>

        <div className="overflow-auto px-6 py-5">
          <div className="grid gap-4 md:grid-cols-[180px_1.2fr_180px_auto]">
            <Field label="方向">
              <PortalDropdown
                value={entryType}
                onChange={(value) => setEntryType(value as FinancialAgingEntryType)}
                options={[
                  { value: "全部", label: "全部方向" },
                  { value: "收入", label: "应收" },
                  { value: "支出", label: "应付" },
                ]}
              />
            </Field>
            <Field label="往来单位">
              <>
                <input
                  list="finance-aging-counterparty-options"
                  value={counterpartyName}
                  onChange={(e) => setCounterpartyName(e.target.value)}
                  placeholder="不填则统计全部往来单位"
                  className="input-ink w-full"
                />
                <datalist id="finance-aging-counterparty-options">
                  {(meta?.counterparties ?? []).map((item) => (
                    <option key={item.id} value={item.name} />
                  ))}
                </datalist>
              </>
            </Field>
            <Field label="截止日期">
              <input
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                className="input-ink w-full"
              />
            </Field>
            <div className="flex items-end">
              <button type="button" onClick={handleGenerate} className="btn-ink">
                {agingQuery.isFetching ? <Loader2 size={14} className="animate-spin" /> : <Clock3 size={14} />}
                生成账龄
              </button>
            </div>
          </div>

          {aging ? (
            <>
              <div
                className="mt-6 flex flex-wrap items-center justify-between gap-3 px-5 py-4"
                style={{
                  borderRadius: "var(--radius-lg)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                }}
              >
                <div className="text-[13px]">
                  <div className="font-medium" style={{ color: "var(--color-ink)" }}>
                    {aging.company_name}
                  </div>
                  <div className="mt-1" style={{ color: "var(--color-ink-muted)" }}>
                    {aging.counterparty_name || "全部往来单位"}
                    <span className="mx-2" style={{ color: "var(--color-ink-faint)" }}>
                      ·
                    </span>
                    {aging.entry_type === "全部" ? "全部方向" : aging.entry_type === "收入" ? "应收" : "应付"}
                    <span className="mx-2" style={{ color: "var(--color-ink-faint)" }}>
                      ·
                    </span>
                    截止 <span className="font-mono">{formatDate(aging.as_of_date)}</span>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button type="button" onClick={() => downloadAgingCsv(aging)} className="btn-outline">
                    <FileDown size={13} />
                    导出 CSV
                  </button>
                  <button type="button" onClick={() => printAging(aging)} className="btn-outline">
                    <Printer size={13} />
                    打印
                  </button>
                </div>
              </div>

              <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                <StatCard label="未结清总额" value={formatPrice(Number(aging.summary.total_amount))} icon={Wallet} tone="warning" />
                <StatCard label="往来单位数" value={`${aging.summary.total_counterparties}`} icon={Search} tone="ink" />
                <StatCard label="未结清单据" value={`${aging.summary.total_records}`} icon={FileDown} tone="ink" />
                <StatCard label="最长账龄" value={`${aging.summary.max_aging_days} 天`} icon={Clock3} tone="danger" />
              </div>

              <div className="mt-3 grid gap-3 md:grid-cols-4">
                {aging.buckets.map((bucket) => (
                  <MiniMetric
                    key={bucket.key}
                    label={bucket.label}
                    value={formatPrice(Number(bucket.total_amount))}
                  />
                ))}
              </div>

              <div className="mt-5 card-flat overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[1100px] text-[13px]">
                    <thead>
                      <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                        <TH>往来单位</TH>
                        <TH>方向</TH>
                        <TH align="right">0–30天</TH>
                        <TH align="right">31–60天</TH>
                        <TH align="right">61–90天</TH>
                        <TH align="right">90+天</TH>
                        <TH align="right">合计</TH>
                        <TH align="right">单据数</TH>
                        <TH align="right">最长账龄</TH>
                        <TH>最近单据日期</TH>
                      </tr>
                    </thead>
                    <tbody>
                      {aging.items.length === 0 ? (
                        <tr>
                          <td
                            colSpan={10}
                            className="px-4 py-20 text-center text-[13px]"
                            style={{ color: "var(--color-ink-subtle)" }}
                          >
                            截止当前日期没有匹配到未结清记录
                          </td>
                        </tr>
                      ) : (
                        aging.items.map((item) => (
                          <tr
                            key={`${item.counterparty_name}-${item.entry_type}`}
                            style={{ borderTop: "1px solid var(--color-hairline)" }}
                          >
                            <TD>
                              <span style={{ fontWeight: 500 }}>{item.counterparty_name}</span>
                            </TD>
                            <TD>
                              <span
                                className={item.entry_type === "收入" ? "pill pill-success" : "pill pill-danger"}
                              >
                                {item.entry_type === "收入" ? "应收" : "应付"}
                              </span>
                            </TD>
                            <TD align="right" mono muted>{formatPrice(Number(item.current_amount))}</TD>
                            <TD align="right" mono muted>{formatPrice(Number(item.days_31_60_amount))}</TD>
                            <TD align="right" mono muted>{formatPrice(Number(item.days_61_90_amount))}</TD>
                            <TD align="right" mono muted>{formatPrice(Number(item.days_91_plus_amount))}</TD>
                            <TD align="right" mono>
                              <span style={{ fontWeight: 500 }}>{formatPrice(Number(item.total_amount))}</span>
                            </TD>
                            <TD align="right" mono muted>{item.record_count}</TD>
                            <TD align="right" mono>
                              <span style={{ color: "var(--color-warning)" }}>{item.oldest_days} 天</span>
                            </TD>
                            <TD mono muted>{formatDate(item.latest_occurred_at)}</TD>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div
              className="mt-8 px-6 py-14 text-center text-[13px]"
              style={{
                borderRadius: "var(--radius-lg)",
                border: "1px dashed var(--color-hairline-strong)",
                backgroundColor: "var(--color-surface-muted)",
                color: "var(--color-ink-subtle)",
              }}
            >
              选择方向、往来单位和截止日期后，这里会显示账龄分析结果。
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function StatementDialog({
  open,
  meta,
  onClose,
}: {
  open: boolean;
  meta: FinancialMeta | undefined;
  onClose: () => void;
}) {
  const [counterpartyName, setCounterpartyName] = useState("");
  const [startDate, setStartDate] = useState(firstDayOfMonthString());
  const [endDate, setEndDate] = useState(todayString());
  const [submittedParams, setSubmittedParams] = useState<{
    counterparty_name: string;
    start_date?: string;
    end_date?: string;
  } | null>(null);

  const statementQuery = useFinancialStatement(submittedParams, open);
  const statement = statementQuery.data;

  useEffect(() => {
    if (!open) return;
    setCounterpartyName("");
    setStartDate(firstDayOfMonthString());
    setEndDate(todayString());
    setSubmittedParams(null);
  }, [open]);

  if (!open) return null;

  function handleGenerate() {
    const normalizedCounterpartyName = counterpartyName.trim();
    if (!normalizedCounterpartyName) return;
    setSubmittedParams({
      counterparty_name: normalizedCounterpartyName,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
    });
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden card-editorial animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between px-7 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <p className="label-caps mb-1">Statement · 对账</p>
            <h3 className="text-[19px] font-medium tracking-tight">对账结算单</h3>
            <p className="mt-1.5 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
              按往来单位和时间区间汇总经营收支，并支持打印或导出 CSV。
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="关闭"
            className="btn-ghost h-8 w-8 p-0 rounded-full"
          >
            <X size={16} />
          </button>
        </div>

        <div className="overflow-auto px-6 py-5">
          <div className="grid gap-4 md:grid-cols-[1.2fr_180px_180px_auto]">
            <Field label="往来单位">
              <>
                <input
                  list="finance-counterparty-options"
                  value={counterpartyName}
                  onChange={(e) => setCounterpartyName(e.target.value)}
                  placeholder="输入或选择往来单位"
                  className="input-ink w-full"
                />
                <datalist id="finance-counterparty-options">
                  {(meta?.counterparties ?? []).map((item) => (
                    <option key={item.id} value={item.name} />
                  ))}
                </datalist>
              </>
            </Field>
            <Field label="开始日期">
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="input-ink w-full"
              />
            </Field>
            <Field label="结束日期">
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="input-ink w-full"
              />
            </Field>
            <div className="flex items-end">
              <button
                type="button"
                onClick={handleGenerate}
                disabled={!counterpartyName.trim()}
                className="btn-ink disabled:cursor-not-allowed disabled:opacity-60"
              >
                {statementQuery.isFetching ? <Loader2 size={14} className="animate-spin" /> : <FileDown size={14} />}
                生成结算单
              </button>
            </div>
          </div>

          {statement ? (
            <>
              <div
                className="mt-6 flex flex-wrap items-center justify-between gap-3 px-5 py-4"
                style={{
                  borderRadius: "var(--radius-lg)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                }}
              >
                <div className="text-[13px]">
                  <div className="font-medium" style={{ color: "var(--color-ink)" }}>
                    {statement.company_name}
                  </div>
                  <div className="mt-1" style={{ color: "var(--color-ink-muted)" }}>
                    {statement.counterparty_name}
                    <span className="mx-2" style={{ color: "var(--color-ink-faint)" }}>
                      ·
                    </span>
                    <span className="font-mono">{formatDate(statement.start_date)}</span>
                    <span className="mx-1.5" style={{ color: "var(--color-ink-faint)" }}>
                      →
                    </span>
                    <span className="font-mono">{formatDate(statement.end_date)}</span>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button type="button" onClick={() => downloadStatementCsv(statement)} className="btn-outline">
                    <FileDown size={13} />
                    导出 CSV
                  </button>
                  <button type="button" onClick={() => printStatement(statement)} className="btn-outline">
                    <Printer size={13} />
                    打印
                  </button>
                </div>
              </div>

              <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                <StatCard label="期初未结清" value={formatPrice(Number(statement.summary.opening_balance))} icon={Wallet} tone="ink" />
                <StatCard label="本期收入" value={formatPrice(Number(statement.summary.period_income))} icon={TrendingUp} tone="success" />
                <StatCard label="本期支出" value={formatPrice(Number(statement.summary.period_expense))} icon={TrendingDown} tone="danger" />
                <StatCard label="期末未结清" value={formatPrice(Number(statement.summary.closing_balance))} icon={Clock3} tone="warning" />
              </div>

              <div className="mt-3 grid gap-3 md:grid-cols-4">
                <MiniMetric label="本期净额" value={statement.summary.period_net} />
                <MiniMetric label="未结清收入" value={statement.summary.unsettled_income} />
                <MiniMetric label="未结清支出" value={statement.summary.unsettled_expense} />
                <MiniMetric label="期间单据数" value={`${statement.summary.record_count} 条`} />
              </div>

              <div className="mt-5 card-flat overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[1100px] text-[13px]">
                    <thead>
                      <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                        <TH>日期</TH>
                        <TH>单号</TH>
                        <TH>类型</TH>
                        <TH>分类</TH>
                        <TH align="right">金额</TH>
                        <TH align="right">未结清</TH>
                        <TH>状态</TH>
                        <TH>资金账户</TH>
                        <TH>关联单据</TH>
                        <TH>凭证</TH>
                      </tr>
                    </thead>
                    <tbody>
                      {statement.items.length === 0 ? (
                        <tr>
                          <td
                            colSpan={10}
                            className="px-4 py-20 text-center text-[13px]"
                            style={{ color: "var(--color-ink-subtle)" }}
                          >
                            当前时间区间内没有匹配到收支记录
                          </td>
                        </tr>
                      ) : (
                        statement.items.map((item) => (
                          <tr key={item.id} style={{ borderTop: "1px solid var(--color-hairline)" }}>
                            <TD muted mono>{formatDate(item.occurred_at)}</TD>
                            <TD mono>
                              <span style={{ fontWeight: 500 }}>{item.record_no}</span>
                            </TD>
                            <TD>
                              <span
                                className={item.entry_type === "收入" ? "pill pill-success" : "pill pill-danger"}
                              >
                                {item.entry_type}
                              </span>
                            </TD>
                            <TD muted>{item.category}</TD>
                            <TD align="right" mono>
                              <span style={{ fontWeight: 500 }}>{formatPrice(Number(item.amount))}</span>
                            </TD>
                            <TD align="right" mono>
                              <span style={{ color: "var(--color-warning)" }}>
                                {formatPrice(Number(item.unsettled_amount))}
                              </span>
                            </TD>
                            <TD>
                              <span
                                className={item.status === "已结清" ? "pill pill-success" : "pill pill-warning"}
                              >
                                <span className="dot" />
                                {item.status}
                              </span>
                            </TD>
                            <TD muted>{item.account_name || "—"}</TD>
                            <TD muted>
                              {item.related_order_type === "无"
                                ? "—"
                                : `${item.related_order_type} ${item.related_order_no ?? ""}`.trim()}
                            </TD>
                            <TD muted>
                              <span className="pill">
                                <Paperclip size={10} />
                                <span className="font-mono">{item.attachment_count}</span>
                              </span>
                            </TD>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div
              className="mt-8 px-6 py-14 text-center text-[13px]"
              style={{
                borderRadius: "var(--radius-lg)",
                border: "1px dashed var(--color-hairline-strong)",
                backgroundColor: "var(--color-surface-muted)",
                color: "var(--color-ink-subtle)",
              }}
            >
              选择往来单位并生成后，这里会显示对账结算单预览。
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function MiniMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="card-flat px-4 py-3">
      <div className="label-caps">{label}</div>
      <div
        className="mt-2 font-display text-[18px] tracking-tight tabular-nums"
        style={{ color: "var(--color-ink)" }}
      >
        {value}
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
    </label>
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

function TH({
  children,
  align = "left",
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
}) {
  return (
    <th
      className="px-4 py-3 text-[10px] font-medium uppercase tracking-[0.08em]"
      style={{
        textAlign: align,
        color: "var(--color-ink-subtle)",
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
  muted = false,
  mono = false,
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
  muted?: boolean;
  mono?: boolean;
}) {
  return (
    <td
      className={`px-4 py-3.5 ${mono ? "font-mono tabular-nums" : ""}`}
      style={{
        textAlign: align,
        color: muted ? "var(--color-ink-muted)" : "var(--color-ink)",
      }}
    >
      {children}
    </td>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
  tone = "ink",
}: {
  icon: typeof TrendingUp;
  label: string;
  value: string;
  tone?: "ink" | "success" | "danger" | "warning";
}) {
  const style: Record<string, { bg: string; fg: string }> = {
    ink: { bg: "var(--color-ink)", fg: "hsl(0 0% 100%)" },
    success: { bg: "var(--color-success-wash)", fg: "var(--color-success)" },
    danger: { bg: "var(--color-danger-wash)", fg: "var(--color-danger)" },
    warning: { bg: "var(--color-warning-wash)", fg: "var(--color-warning)" },
  };
  const s = style[tone];
  return (
    <div className="card-flat p-5">
      <div className="flex items-center justify-between">
        <span className="label-caps">{label}</span>
        <span
          className="flex h-5 w-5 items-center justify-center rounded-sm"
          style={{ backgroundColor: s.bg, color: s.fg }}
        >
          <Icon size={12} />
        </span>
      </div>
      <div
        className="mt-3 font-display text-[28px] tracking-tight tabular-nums"
        style={{ color: "var(--color-ink)" }}
      >
        {value}
      </div>
    </div>
  );
}
