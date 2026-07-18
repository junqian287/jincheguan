"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ChevronDown, Loader2, Search, Wallet } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import {
  createFinancialRecord,
  fetchFinancialMeta,
  fetchFinancialRecords,
} from "@/features/finance/api/financial";
import {
  FINANCIAL_AGING_KEY,
  FINANCIAL_META_KEY,
  FINANCIAL_RECORDS_KEY,
  FINANCIAL_STATEMENT_KEY,
  FINANCIAL_STATS_KEY,
} from "@/features/finance/hooks/useFinancialRecords";
import type {
  FinancialEntryType,
  FinancialFilters,
  FinancialRecord,
  FinancialRecordStatus,
} from "@/features/finance/types/financial";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn, formatPrice } from "@/shared/lib/utils";

type QuickEntryType = FinancialEntryType;

const DEFAULT_RECORD_FILTERS: Partial<FinancialFilters> = {
  entry_type: "全部",
  status: "全部",
  search: "",
  limit: 20,
};

export function MobileFinanceRecordsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canManageFinance = hasPermission(user, "finance.manage");
  const currentHandlerName = user?.real_name?.trim() || user?.username?.trim() || "";

  const [filters, setFilters] = useState(DEFAULT_RECORD_FILTERS);
  const [searchDraft, setSearchDraft] = useState("");
  const [entryType, setEntryType] = useState<QuickEntryType>("收入");
  const [category, setCategory] = useState("");
  const [amount, setAmount] = useState("");
  const [counterpartyId, setCounterpartyId] = useState("");
  const [accountId, setAccountId] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("");
  const [status, setStatus] = useState<FinancialRecordStatus>("已结清");
  const [remark, setRemark] = useState("");
  const [lastCreated, setLastCreated] = useState<FinancialRecord | null>(null);

  const metaQuery = useQuery({
    queryKey: [FINANCIAL_META_KEY, "mobile"],
    queryFn: fetchFinancialMeta,
    enabled: canManageFinance,
    staleTime: 60_000,
  });
  const recordsQuery = useQuery({
    queryKey: [FINANCIAL_RECORDS_KEY, "mobile", filters],
    queryFn: () => fetchFinancialRecords(filters),
    enabled: canManageFinance,
  });

  const categoryOptions = useMemo(
    () => (entryType === "收入" ? metaQuery.data?.income_categories ?? [] : metaQuery.data?.expense_categories ?? []),
    [entryType, metaQuery.data?.expense_categories, metaQuery.data?.income_categories]
  );
  const counterparties = metaQuery.data?.counterparties ?? [];
  const accounts = metaQuery.data?.accounts ?? [];
  const paymentMethods = useMemo(
    () => metaQuery.data?.payment_methods ?? [],
    [metaQuery.data?.payment_methods]
  );
  const selectedCounterparty = counterparties.find((item) => item.id === counterpartyId) ?? null;
  const selectedAccount = accounts.find((item) => item.id === accountId) ?? null;

  useEffect(() => {
    if (categoryOptions.length === 0) {
      setCategory("");
      return;
    }
    if (!categoryOptions.includes(category)) {
      setCategory(categoryOptions[0]);
    }
  }, [category, categoryOptions]);

  useEffect(() => {
    if (!paymentMethod && paymentMethods.length > 0) {
      setPaymentMethod(paymentMethods[0]);
    }
  }, [paymentMethod, paymentMethods]);

  const createMutation = useMutation({
    mutationFn: createFinancialRecord,
    onSuccess: (record) => {
      setLastCreated(record);
      setAmount("");
      setRemark("");
      void queryClient.invalidateQueries({ queryKey: [FINANCIAL_RECORDS_KEY] });
      void queryClient.invalidateQueries({ queryKey: [FINANCIAL_STATS_KEY] });
      void queryClient.invalidateQueries({ queryKey: [FINANCIAL_META_KEY] });
      void queryClient.invalidateQueries({ queryKey: [FINANCIAL_STATEMENT_KEY] });
      void queryClient.invalidateQueries({ queryKey: [FINANCIAL_AGING_KEY] });
      toast.success(`${entryType === "收入" ? "收款" : "付款"}记录已保存`);
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  function updateFilters(partial: Partial<FinancialFilters>) {
    setFilters((current) => ({ ...current, ...partial }));
  }

  function handleSearch() {
    updateFilters({ search: searchDraft.trim() });
  }

  function validateQuickRecord() {
    const parsedAmount = Number(amount);
    if (!category.trim()) return "请选择收支分类";
    if (!Number.isFinite(parsedAmount) || parsedAmount <= 0) return "请输入正确金额";
    if (status === "已结清" && !accountId) return "已结清记录请选择资金账户";
    if (status === "已结清" && !paymentMethod) return "已结清记录请选择支付方式";
    return null;
  }

  function handleCreateRecord() {
    const error = validateQuickRecord();
    if (error) {
      toast.error(error);
      return;
    }

    createMutation.mutate({
      entry_type: entryType,
      category,
      amount: Number(amount),
      occurred_at: new Date().toISOString(),
      account_id: accountId || undefined,
      account_name: selectedAccount?.name,
      counterparty_id: counterpartyId || undefined,
      counterparty_name: selectedCounterparty?.name,
      handler_name: currentHandlerName || undefined,
      payment_method: paymentMethod || undefined,
      status,
      related_order_type: "无",
      remark: remark.trim() || undefined,
    });
  }

  if (!canManageFinance) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice
          title="暂无财务权限"
          text="请联系管理员开通财务收支权限后再使用手机端财务。"
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="px-1">
        <h1 className="text-[20px] font-semibold text-[#111827]">财务收支</h1>
        <div className="mt-1 text-[12px] text-[#64748b]">查看收支、应收应付，并快速记一笔</div>
      </header>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <SectionTitle title="快速记一笔" />

        <div className="grid grid-cols-2 rounded-xl border border-[#e5e7eb] bg-[#f8fafc] p-1">
          {(["收入", "支出"] as QuickEntryType[]).map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => {
                setEntryType(item);
                setCategory("");
              }}
              className={cn(
                "h-9 rounded-lg text-[13px] font-medium",
                entryType === item ? "bg-[#111827] text-white" : "text-[#475569]"
              )}
            >
              {item === "收入" ? "收款" : "付款"}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-2">
          <MobileSelect
            label="分类"
            value={category}
            onChange={setCategory}
            placeholder={metaQuery.isLoading ? "加载分类中" : "请选择分类"}
            options={categoryOptions.map((item) => ({ value: item, label: item }))}
          />
          <MobileMoneyInput label="金额" value={amount} onChange={setAmount} />
        </div>

        <MobileSelect
          label="往来单位"
          value={counterpartyId}
          onChange={setCounterpartyId}
          placeholder="可不选择"
          options={counterparties.map((item) => ({ value: item.id, label: item.name }))}
        />

        <div className="grid grid-cols-2 gap-2">
          <MobileSelect
            label="资金账户"
            value={accountId}
            onChange={setAccountId}
            placeholder="请选择账户"
            options={accounts.map((item) => ({
              value: item.id,
              label: `${item.name} · ${item.account_type}`,
              description: `余额 ¥${formatPrice(item.balance)}`,
            }))}
          />
          <MobileSelect
            label="支付方式"
            value={paymentMethod}
            onChange={setPaymentMethod}
            placeholder="请选择方式"
            options={paymentMethods.map((item) => ({ value: item, label: item }))}
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          {(["已结清", "未结清"] as FinancialRecordStatus[]).map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setStatus(item)}
              className={cn(
                "h-10 rounded-xl border text-[13px] font-medium",
                status === item ? "border-[#111827] bg-[#111827] text-white" : "border-[#e5e7eb] bg-white text-[#475569]"
              )}
            >
              {item}
            </button>
          ))}
        </div>

        <label className="block">
          <span className="mb-1 block text-[12px] font-medium text-[#64748b]">备注</span>
          <textarea
            value={remark}
            onChange={(event) => setRemark(event.target.value)}
            rows={2}
            placeholder="可填写业务说明"
            className="w-full resize-none rounded-xl border border-[#e5e7eb] bg-white px-3 py-2 text-[14px] text-[#111827] outline-none placeholder:text-[#94a3b8] focus:border-[#111827]"
          />
        </label>

        <button
          type="button"
          onClick={handleCreateRecord}
          disabled={createMutation.isPending}
          className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#111827] text-[14px] font-semibold text-white disabled:cursor-not-allowed disabled:bg-[#94a3b8]"
        >
          {createMutation.isPending ? <Loader2 size={17} className="animate-spin" /> : <Wallet size={17} />}
          保存{entryType === "收入" ? "收款" : "付款"}记录
        </button>
      </section>

      {lastCreated ? (
        <section className="rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] p-4 text-[13px] text-[#166534]">
          最近保存：{lastCreated.record_no} · {lastCreated.category} · ¥{formatPrice(lastCreated.amount)}
        </section>
      ) : null}

      <section className="space-y-3">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-[16px] font-semibold text-[#111827]">收支记录</h2>
          <span className="text-[12px] text-[#64748b]">共 {recordsQuery.data?.total ?? 0} 条</span>
        </div>

        <div className="grid grid-cols-3 gap-2">
          {["全部", "收入", "支出"].map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => updateFilters({ entry_type: item })}
              className={cn(
                "h-9 rounded-xl border text-[12px] font-medium",
                filters.entry_type === item ? "border-[#111827] bg-[#111827] text-white" : "border-[#e5e7eb] bg-white text-[#475569]"
              )}
            >
              {item}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-3 gap-2">
          {["全部", "已结清", "未结清"].map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => updateFilters({ status: item })}
              className={cn(
                "h-9 rounded-xl border text-[12px] font-medium",
                filters.status === item ? "border-[#111827] bg-[#111827] text-white" : "border-[#e5e7eb] bg-white text-[#475569]"
              )}
            >
              {item}
            </button>
          ))}
        </div>

        <div className="flex gap-2">
          <label className="flex h-11 min-w-0 flex-1 items-center gap-2 rounded-xl border border-[#e5e7eb] bg-white px-3">
            <Search size={17} className="text-[#94a3b8]" />
            <input
              value={searchDraft}
              onChange={(event) => setSearchDraft(event.target.value)}
              placeholder="搜索单号、往来单位、备注"
              className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#94a3b8]"
            />
          </label>
          <button
            type="button"
            onClick={handleSearch}
            className="h-11 rounded-xl bg-[#111827] px-4 text-[14px] font-medium text-white"
          >
            搜索
          </button>
        </div>

        {recordsQuery.isLoading ? <ListNotice text="正在加载收支记录..." /> : null}
        {recordsQuery.error ? <ListNotice text={errorMessage(recordsQuery.error)} tone="danger" /> : null}
        {!recordsQuery.isLoading && !recordsQuery.error && (recordsQuery.data?.items.length ?? 0) === 0 ? (
          <ListNotice text="没有匹配的收支记录" />
        ) : null}
        {(recordsQuery.data?.items ?? []).map((record) => (
          <FinancialRecordCard key={record.id} record={record} />
        ))}
      </section>
    </div>
  );
}

function SectionTitle({ title }: { title: string }) {
  return <h2 className="text-[16px] font-semibold text-[#111827]">{title}</h2>;
}

function MobileSelect({
  label,
  value,
  options,
  placeholder,
  onChange,
}: {
  label: string;
  value: string;
  options: Array<{ value: string; label: string; description?: string }>;
  placeholder: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-[12px] font-medium text-[#64748b]">{label}</span>
      <div className="relative">
        <select
          value={value}
          onChange={(event) => onChange(event.target.value)}
          className="h-11 w-full appearance-none rounded-xl border border-[#e5e7eb] bg-white px-3 pr-9 text-[14px] text-[#111827] outline-none focus:border-[#111827]"
        >
          <option value="">{placeholder}</option>
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.description ? `${option.label}｜${option.description}` : option.label}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#94a3b8]" size={16} />
      </div>
    </label>
  );
}

function MobileMoneyInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-[12px] font-medium text-[#64748b]">{label}</span>
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        inputMode="decimal"
        placeholder="0"
        className="h-11 w-full rounded-xl border border-[#e5e7eb] bg-white px-3 text-[14px] text-[#111827] outline-none placeholder:text-[#94a3b8] focus:border-[#111827]"
      />
    </label>
  );
}

function FinancialRecordCard({ record }: { record: FinancialRecord }) {
  const income = record.entry_type === "收入";
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="font-mono text-[12px] text-[#64748b]">{record.record_no}</div>
          <div className="mt-1 truncate text-[15px] font-semibold text-[#111827]">
            {record.category}
          </div>
          <div className="mt-1 truncate text-[12px] text-[#64748b]">
            {record.counterparty_name || "未记录往来单位"} · {record.account_name || "未选账户"}
          </div>
        </div>
        <div className={cn("shrink-0 text-right text-[17px] font-semibold", income ? "text-[#166534]" : "text-[#b91c1c]")}>
          {income ? "+" : "-"}¥{formatPrice(record.amount)}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-[12px]">
        <Pill label={record.entry_type} tone={income ? "success" : "danger"} />
        <Pill label={record.status} tone={record.status === "已结清" ? "neutral" : "warning"} />
        {record.payment_method ? <Pill label={record.payment_method} tone="neutral" /> : null}
        <Pill label={formatDate(record.occurred_at)} tone="neutral" />
      </div>
      {record.remark ? (
        <div className="mt-3 rounded-lg bg-[#f8fafc] p-2 text-[12px] text-[#64748b]">
          {record.remark}
        </div>
      ) : null}
    </article>
  );
}

function Pill({ label, tone }: { label: string; tone: "success" | "danger" | "warning" | "neutral" }) {
  return (
    <span
      className={cn(
        "rounded-full px-2.5 py-1 font-medium",
        tone === "success" && "bg-[#dcfce7] text-[#166534]",
        tone === "danger" && "bg-[#fee2e2] text-[#991b1b]",
        tone === "warning" && "bg-[#fef3c7] text-[#92400e]",
        tone === "neutral" && "bg-[#f1f5f9] text-[#475569]"
      )}
    >
      {label}
    </span>
  );
}

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="w-full rounded-xl border border-[#fed7aa] bg-[#fff7ed] p-5 text-center text-[#9a3412]">
      <div className="mx-auto flex justify-center">
        <AlertTriangle size={22} />
      </div>
      <h1 className="mt-3 text-[17px] font-semibold">{title}</h1>
      <p className="mt-2 text-[13px] leading-6">{text}</p>
    </div>
  );
}

function ListNotice({
  text,
  tone = "muted",
}: {
  text: string;
  tone?: "muted" | "danger";
}) {
  return (
    <div
      className={cn(
        "rounded-xl border px-4 py-6 text-center text-[13px]",
        tone === "danger"
          ? "border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]"
          : "border-dashed border-[#cbd5e1] bg-white text-[#64748b]"
      )}
    >
      {text}
    </div>
  );
}

function formatDate(value: string | null | undefined) {
  if (!value) return "未记录";
  return new Date(value).toLocaleDateString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  });
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "加载失败";
}
