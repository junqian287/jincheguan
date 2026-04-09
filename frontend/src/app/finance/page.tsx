"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  Clock3,
  Loader2,
  Pencil,
  Plus,
  Search,
  Trash2,
  TrendingDown,
  TrendingUp,
  Wallet,
  X,
} from "lucide-react";
import { useAuth } from "@/components/layout/AuthProvider";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import {
  useCreateFinancialRecord,
  useDeleteFinancialRecord,
  useFinancialMeta,
  useFinancialRecords,
  useFinancialStats,
  useUpdateFinancialRecord,
} from "@/lib/hooks/useFinancialRecords";
import { cn, formatPrice } from "@/lib/utils";
import type {
  FinancialEntryType,
  FinancialFilters,
  FinancialMeta,
  FinancialRecord,
  FinancialRecordPayload,
  FinancialRecordStatus,
  RelatedOrderType,
} from "@/types/financial";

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

export default function FinancePage() {
  const { user } = useAuth();
  const [filters, setFilters] = useState<FinancialFilters>(DEFAULT_FILTERS);
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);
  const [dialog, setDialog] = useState<DialogState>({ open: false, record: null });

  const { data: stats } = useFinancialStats();
  const { data: meta } = useFinancialMeta();
  const { data: listData, isLoading } = useFinancialRecords({
    ...filters,
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE,
  });
  const createMutation = useCreateFinancialRecord();
  const updateMutation = useUpdateFinancialRecord();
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

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex h-14 flex-shrink-0 items-center justify-between border-b border-gray-100 bg-white px-8">
        <h1 className="text-sm font-semibold text-gray-900">经营收支</h1>
        <button
          onClick={() => setDialog({ open: true, record: null })}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700"
        >
          <Plus size={16} />
          新增收支
        </button>
      </header>

      <div className="flex-1 overflow-auto px-8 py-6">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <StatCard icon={TrendingUp} label="本月收入" value={formatPrice(Number(stats?.month_income ?? 0))} />
          <StatCard icon={TrendingDown} label="本月支出" value={formatPrice(Number(stats?.month_expense ?? 0))} />
          <StatCard icon={Wallet} label="本月净额" value={formatPrice(Number(stats?.month_net ?? 0))} />
          <StatCard icon={Clock3} label="未结清金额" value={formatPrice(Number(stats?.unsettled_amount ?? 0))} />
        </div>

        <div className="mt-5 rounded-2xl border border-gray-100 bg-white p-5">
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
                className="h-10 rounded-xl"
              />
            </FilterField>
            <FilterField label="分类">
              <PortalDropdown
                value={filters.category}
                onChange={(value) => updateFilters({ category: value })}
                options={categoryOptions.map((item) => ({ value: item, label: item }))}
                className="h-10 rounded-xl"
              />
            </FilterField>
            <FilterField label="状态">
              <PortalDropdown
                value={filters.status}
                onChange={(value) => updateFilters({ status: value })}
                options={["全部", "已结清", "未结清"].map((item) => ({ value: item, label: item }))}
                className="h-10 rounded-xl"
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
                className="h-10 rounded-xl"
              />
            </FilterField>
            <FilterField label="开始日期">
              <input
                type="date"
                value={filters.start_date}
                onChange={(e) => updateFilters({ start_date: e.target.value })}
                className="h-10 rounded-xl border border-gray-200 px-3 text-sm"
              />
            </FilterField>
            <FilterField label="结束日期">
              <input
                type="date"
                value={filters.end_date}
                onChange={(e) => updateFilters({ end_date: e.target.value })}
                className="h-10 rounded-xl border border-gray-200 px-3 text-sm"
              />
            </FilterField>
            <FilterField label="搜索">
              <div className="relative">
                <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                  placeholder="单号 / 往来单位 / 备注"
                  className="h-10 w-56 rounded-xl border border-gray-200 pl-9 pr-3 text-sm"
                />
              </div>
            </FilterField>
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
            <table className="w-full min-w-[1180px] text-sm">
              <thead className="bg-gray-50 text-xs text-gray-500">
                <tr>
                  <th className="px-4 py-3 text-left font-medium">单号</th>
                  <th className="px-4 py-3 text-left font-medium">类型</th>
                  <th className="px-4 py-3 text-left font-medium">分类</th>
                  <th className="px-4 py-3 text-left font-medium">往来单位</th>
                  <th className="px-4 py-3 text-right font-medium">金额</th>
                  <th className="px-4 py-3 text-left font-medium">状态</th>
                  <th className="px-4 py-3 text-left font-medium">关联单据</th>
                  <th className="px-4 py-3 text-left font-medium">经办人</th>
                  <th className="px-4 py-3 text-left font-medium">日期</th>
                  <th className="px-4 py-3 text-right font-medium">操作</th>
                </tr>
              </thead>
              <tbody>
                {isLoading ? (
                  <tr>
                    <td colSpan={10} className="px-4 py-16 text-center text-gray-400">
                      <Loader2 size={20} className="mx-auto animate-spin" />
                    </td>
                  </tr>
                ) : rows.length === 0 ? (
                  <tr>
                    <td colSpan={10} className="px-4 py-16 text-center text-sm text-gray-400">
                      暂无收支记录
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <tr key={row.id} className="border-t border-gray-100">
                      <td className="px-4 py-4 font-medium text-gray-900">{row.record_no}</td>
                      <td className="px-4 py-4">
                        <span
                          className={cn(
                            "rounded-full px-2.5 py-1 text-xs font-medium",
                            row.entry_type === "收入" ? "bg-green-50 text-green-700" : "bg-red-50 text-red-600"
                          )}
                        >
                          {row.entry_type}
                        </span>
                      </td>
                      <td className="px-4 py-4 text-gray-600">{row.category}</td>
                      <td className="px-4 py-4 text-gray-600">{row.counterparty_name || "—"}</td>
                      <td className="px-4 py-4 text-right font-medium text-gray-900">
                        {formatPrice(Number(row.amount))}
                      </td>
                      <td className="px-4 py-4">
                        <span
                          className={cn(
                            "rounded-full border px-2.5 py-1 text-xs font-medium",
                            row.status === "已结清"
                              ? "border-green-200 bg-green-50 text-green-700"
                              : "border-amber-200 bg-amber-50 text-amber-700"
                          )}
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="px-4 py-4 text-gray-600">
                        {row.related_order_type === "无"
                          ? "—"
                          : `${row.related_order_type} ${row.related_order_no ?? ""}`.trim()}
                      </td>
                      <td className="px-4 py-4 text-gray-600">{row.handler_name || "—"}</td>
                      <td className="px-4 py-4 text-gray-500">{formatDateTime(row.occurred_at)}</td>
                      <td className="px-4 py-4">
                        <div className="flex justify-end gap-2">
                          <button
                            onClick={() => setDialog({ open: true, record: row })}
                            className="rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 transition hover:bg-gray-50"
                          >
                            <Pencil size={14} />
                          </button>
                          <button
                            onClick={() => void handleDelete(row)}
                            disabled={deleteMutation.isPending}
                            className="rounded-lg border border-red-200 px-3 py-1.5 text-xs text-red-600 transition hover:bg-red-50 disabled:opacity-50"
                          >
                            <Trash2 size={14} />
                          </button>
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
  const [counterpartyId, setCounterpartyId] = useState("");
  const [counterpartyName, setCounterpartyName] = useState("");
  const [handlerName, setHandlerName] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("");
  const [status, setStatus] = useState<FinancialRecordStatus>("已结清");
  const [relatedOrderType, setRelatedOrderType] = useState<RelatedOrderType>("无");
  const [relatedOrderId, setRelatedOrderId] = useState("");
  const [remark, setRemark] = useState("");

  const categoryOptions = entryType === "收入" ? meta?.income_categories ?? [] : meta?.expense_categories ?? [];
  const relatedOrderOptions = (meta?.related_order_options ?? []).filter(
    (item) => relatedOrderType !== "无" && item.related_order_type === relatedOrderType
  );

  useEffect(() => {
    if (!open) return;
    if (record) {
      setEntryType(record.entry_type);
      setCategory(record.category);
      setAmount(record.amount);
      setOccurredDate(record.occurred_at.slice(0, 10));
      setCounterpartyId(record.counterparty_id ?? "");
      setCounterpartyName(record.counterparty_name ?? "");
      setHandlerName(record.handler_name ?? defaultHandler);
      setPaymentMethod(record.payment_method ?? "");
      setStatus(record.status);
      setRelatedOrderType(record.related_order_type);
      setRelatedOrderId(record.related_order_id ?? "");
      setRemark(record.remark ?? "");
      return;
    }
    const nextType: FinancialEntryType = "收入";
    setEntryType(nextType);
    setCategory(meta?.income_categories[0] ?? "");
    setAmount("");
    setOccurredDate(todayString());
    setCounterpartyId("");
    setCounterpartyName("");
    setHandlerName(defaultHandler);
    setPaymentMethod(meta?.payment_methods[0] ?? "银行转账");
    setStatus("已结清");
    setRelatedOrderType("无");
    setRelatedOrderId("");
    setRemark("");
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
      entry_type: entryType,
      category: category.trim(),
      amount: normalizedAmount,
      occurred_at: new Date(`${occurredDate}T09:00:00`).toISOString(),
      counterparty_id: counterpartyId || undefined,
      counterparty_name: counterpartyName || undefined,
      handler_name: handlerName.trim() || undefined,
      payment_method: paymentMethod || undefined,
      status,
      related_order_type: relatedOrderType,
      related_order_id: relatedOrderType === "无" ? undefined : relatedOrderId || undefined,
      remark: remark.trim() || undefined,
    });
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4 py-6">
      <div className="flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
          <div>
            <h3 className="text-xl font-semibold text-gray-900">
              {record ? "编辑收支记录" : "新增收支记录"}
            </h3>
            <p className="mt-1 text-sm text-gray-500">用于登记经营过程中的收入、支出与结清状态。</p>
          </div>
          <button
            onClick={onClose}
            className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
          >
            <X size={18} />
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
              />
            </Field>
            <Field label="收支分类">
              <PortalDropdown
                value={category}
                onChange={setCategory}
                options={categoryOptions.map((item) => ({ value: item, label: item }))}
              />
            </Field>
            <Field label="日期">
              <input
                type="date"
                value={occurredDate}
                onChange={(e) => setOccurredDate(e.target.value)}
                className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
              />
            </Field>
            <Field label="金额">
              <input
                type="number"
                min="0"
                step="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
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
              />
            </Field>
            <Field label="支付方式">
              <PortalDropdown
                value={paymentMethod}
                onChange={setPaymentMethod}
                options={(meta?.payment_methods ?? []).map((item) => ({ value: item, label: item }))}
              />
            </Field>
            <Field label="经办人">
              <PortalDropdown
                value={handlerName}
                onChange={setHandlerName}
                options={[
                  ...new Set([defaultHandler, ...(meta?.handlers ?? [])].filter(Boolean)),
                ].map((item) => ({ value: item, label: item }))}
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
                ]}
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
                    label: relatedOrderType === "无" ? "无需关联" : "选择关联单据",
                  },
                  ...relatedOrderOptions.map((item) => ({
                    value: item.id,
                    label: `${item.order_no} · ${item.counterparty_name ?? "未填往来单位"}`,
                  })),
                ]}
                disabled={relatedOrderType === "无"}
              />
            </Field>
            <Field label="备注">
              <textarea
                value={remark}
                onChange={(e) => setRemark(e.target.value)}
                rows={4}
                className="min-h-[112px] w-full rounded-xl border border-gray-200 px-3 py-3 text-sm"
              />
            </Field>
          </div>
        </div>

        <div className="flex justify-end gap-3 border-t border-gray-100 px-6 py-4">
          <button
            onClick={onClose}
            className="rounded-xl border border-gray-200 px-4 py-2 text-sm text-gray-700"
          >
            取消
          </button>
          <button
            onClick={() => void handleSubmit()}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            {busy ? <Loader2 size={16} className="animate-spin" /> : null}
            保存
          </button>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </label>
  );
}

function FilterField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-xs font-medium text-gray-500">{label}</label>
      {children}
    </div>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof TrendingUp;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5">
      <div className="flex items-center justify-between">
        <div className="text-xs text-gray-500">{label}</div>
        <div className="rounded-xl bg-gray-100 p-2 text-gray-600">
          <Icon size={16} />
        </div>
      </div>
      <div className="mt-3 text-2xl font-semibold text-gray-900">{value}</div>
    </div>
  );
}
