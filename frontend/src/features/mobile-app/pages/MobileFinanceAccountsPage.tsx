"use client";

import { Edit3, Loader2, Plus, Search, SlidersHorizontal, Wallet, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  type Account,
  type AccountPayload,
  type AccountStatus,
  type AccountTransaction,
  type AccountTransactionEntryType,
  type AccountType,
  useAccountTransactions,
  useAccounts,
  useAdjustAccount,
  useCreateAccount,
  useUpdateAccount,
} from "@/features/finance";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn, formatPrice } from "@/shared/lib/utils";

const ACCOUNT_TYPES: AccountType[] = ["银行卡", "微信", "支付宝", "现金", "其他"];
const ACCOUNT_STATUSES: AccountStatus[] = ["启用", "停用"];

interface AccountFormState {
  name: string;
  account_type: AccountType;
  institution_name: string;
  account_holder: string;
  initial_balance: string;
  status: AccountStatus;
  remark: string;
}

interface AdjustFormState {
  entry_type: AccountTransactionEntryType;
  amount: string;
  remark: string;
}

const EMPTY_ACCOUNT_FORM: AccountFormState = {
  name: "",
  account_type: "银行卡",
  institution_name: "",
  account_holder: "",
  initial_balance: "0",
  status: "启用",
  remark: "",
};

const EMPTY_ADJUST_FORM: AdjustFormState = {
  entry_type: "收入",
  amount: "",
  remark: "",
};

function buildFormFromAccount(account: Account): AccountFormState {
  return {
    name: account.name,
    account_type: account.account_type,
    institution_name: account.institution_name ?? "",
    account_holder: account.account_holder ?? "",
    initial_balance: "0",
    status: account.status,
    remark: account.remark ?? "",
  };
}

export function MobileFinanceAccountsPage() {
  const { user } = useAuth();
  const canManageAccounts = hasPermission(user, "accounts.manage");
  const [accountSearchInput, setAccountSearchInput] = useState("");
  const [accountSearch, setAccountSearch] = useState("");
  const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null);
  const [accountFormOpen, setAccountFormOpen] = useState(false);
  const [adjustFormOpen, setAdjustFormOpen] = useState(false);
  const [editingAccount, setEditingAccount] = useState<Account | null>(null);
  const [accountForm, setAccountForm] = useState<AccountFormState>(EMPTY_ACCOUNT_FORM);
  const [adjustForm, setAdjustForm] = useState<AdjustFormState>(EMPTY_ADJUST_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [adjustError, setAdjustError] = useState<string | null>(null);

  const accountsQuery = useAccounts(accountSearch, canManageAccounts);
  const createMutation = useCreateAccount();
  const updateMutation = useUpdateAccount();
  const adjustMutation = useAdjustAccount();
  const accounts = useMemo(
    () => accountsQuery.data?.items ?? [],
    [accountsQuery.data?.items]
  );
  const selectedAccount = useMemo(
    () => accounts.find((item) => item.id === selectedAccountId) ?? accounts[0] ?? null,
    [accounts, selectedAccountId]
  );
  const transactionsQuery = useAccountTransactions(selectedAccount?.id, canManageAccounts);
  const transactions = transactionsQuery.data?.items ?? [];
  const isSavingAccount = createMutation.isPending || updateMutation.isPending;

  useEffect(() => {
    if (accounts.length === 0) {
      if (selectedAccountId) setSelectedAccountId(null);
      return;
    }
    if (!selectedAccountId || !accounts.some((item) => item.id === selectedAccountId)) {
      setSelectedAccountId(accounts[0].id);
    }
  }, [accounts, selectedAccountId]);

  function applySearch() {
    setAccountSearch(accountSearchInput.trim());
  }

  function openCreate() {
    setEditingAccount(null);
    setAccountForm(EMPTY_ACCOUNT_FORM);
    setFormError(null);
    setAccountFormOpen(true);
  }

  function openEdit(account: Account) {
    setEditingAccount(account);
    setAccountForm(buildFormFromAccount(account));
    setFormError(null);
    setAccountFormOpen(true);
  }

  function openAdjust(account: Account) {
    setSelectedAccountId(account.id);
    setAdjustForm(EMPTY_ADJUST_FORM);
    setAdjustError(null);
    setAdjustFormOpen(true);
  }

  function closeAccountForm() {
    setAccountFormOpen(false);
    setEditingAccount(null);
    setFormError(null);
  }

  function closeAdjustForm() {
    setAdjustFormOpen(false);
    setAdjustError(null);
  }

  function updateAccountForm<K extends keyof AccountFormState>(key: K, value: AccountFormState[K]) {
    setAccountForm((current) => ({ ...current, [key]: value }));
  }

  function updateAdjustForm<K extends keyof AdjustFormState>(key: K, value: AdjustFormState[K]) {
    setAdjustForm((current) => ({ ...current, [key]: value }));
  }

  async function submitAccountForm() {
    const name = accountForm.name.trim();
    const initialBalance = Number(accountForm.initial_balance);
    if (!name) {
      setFormError("请填写账户名称");
      return;
    }
    if (!editingAccount && (!Number.isFinite(initialBalance) || initialBalance < 0)) {
      setFormError("请输入正确初始余额");
      return;
    }

    const payload: AccountPayload = {
      name,
      account_type: accountForm.account_type,
      institution_name: accountForm.institution_name.trim() || undefined,
      account_holder: accountForm.account_holder.trim() || undefined,
      initial_balance: editingAccount ? 0 : initialBalance,
      status: accountForm.status,
      remark: accountForm.remark.trim() || undefined,
    };

    try {
      const saved = editingAccount
        ? await updateMutation.mutateAsync({ id: editingAccount.id, payload })
        : await createMutation.mutateAsync(payload);
      setSelectedAccountId(saved.id);
      closeAccountForm();
    } catch {
      // Mutation hooks already show the backend error toast.
    }
  }

  async function submitAdjustForm() {
    if (!selectedAccount) return;
    const amount = Number(adjustForm.amount);
    if (!Number.isFinite(amount) || amount <= 0) {
      setAdjustError("请输入正确调账金额");
      return;
    }
    try {
      await adjustMutation.mutateAsync({
        id: selectedAccount.id,
        payload: {
          entry_type: adjustForm.entry_type,
          amount,
          remark: adjustForm.remark.trim() || undefined,
        },
      });
      closeAdjustForm();
    } catch {
      // Mutation hooks already show the backend error toast.
    }
  }

  if (!canManageAccounts) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice
          title="暂无资金账户权限"
          text="请联系管理员开通资金账户权限后再使用手机端账户和流水。"
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">资金账户</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">查看账户余额、流水，并处理调账</div>
        </div>
        <button
          type="button"
          onClick={openCreate}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#111827] px-3 text-[12px] font-medium text-white"
        >
          <Plus size={14} />
          新增
        </button>
      </header>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
          <input
            value={accountSearchInput}
            onChange={(event) => setAccountSearchInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") applySearch();
            }}
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
            placeholder="搜索账户名称、开户信息、持有人"
          />
        </div>
        <button
          type="button"
          onClick={applySearch}
          className="h-10 w-full rounded-xl bg-[#111827] text-[13px] font-medium text-white"
        >
          搜索账户
        </button>
      </section>

      {accountFormOpen ? (
        <AccountForm
          editing={Boolean(editingAccount)}
          form={accountForm}
          error={formError}
          saving={isSavingAccount}
          onChange={updateAccountForm}
          onCancel={closeAccountForm}
          onSubmit={submitAccountForm}
        />
      ) : null}

      {adjustFormOpen && selectedAccount ? (
        <AdjustForm
          account={selectedAccount}
          form={adjustForm}
          error={adjustError}
          saving={adjustMutation.isPending}
          onChange={updateAdjustForm}
          onCancel={closeAdjustForm}
          onSubmit={submitAdjustForm}
        />
      ) : null}

      <section className="space-y-2">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-[16px] font-semibold text-[#111827]">账户列表</h2>
          <span className="text-[12px] text-[#64748b]">{accountsQuery.isFetching ? "同步中" : `${accounts.length} 个`}</span>
        </div>
        {accountsQuery.isLoading ? (
          <LoadingState text="正在同步资金账户" />
        ) : accounts.length === 0 ? (
          <EmptyState text="暂无资金账户" />
        ) : (
          <div className="space-y-2">
            {accounts.map((account) => (
              <AccountCard
                key={account.id}
                account={account}
                selected={selectedAccount?.id === account.id}
                onSelect={() => setSelectedAccountId(account.id)}
                onEdit={() => openEdit(account)}
                onAdjust={() => openAdjust(account)}
              />
            ))}
          </div>
        )}
      </section>

      <section className="space-y-2">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-[16px] font-semibold text-[#111827]">最近流水</h2>
          <span className="text-[12px] text-[#64748b]">{selectedAccount?.name ?? "未选择账户"}</span>
        </div>
        {!selectedAccount ? (
          <EmptyState text="请选择账户查看流水" />
        ) : transactionsQuery.isLoading ? (
          <LoadingState text="正在同步账户流水" />
        ) : transactions.length === 0 ? (
          <EmptyState text="暂无账户流水" />
        ) : (
          <div className="space-y-2">
            {transactions.slice(0, 12).map((transaction) => (
              <TransactionCard key={transaction.id} transaction={transaction} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function AccountForm({
  editing,
  form,
  error,
  saving,
  onChange,
  onCancel,
  onSubmit,
}: {
  editing: boolean;
  form: AccountFormState;
  error: string | null;
  saving: boolean;
  onChange: <K extends keyof AccountFormState>(key: K, value: AccountFormState[K]) => void;
  onCancel: () => void;
  onSubmit: () => void;
}) {
  return (
    <section className="space-y-3 rounded-xl border border-[#cbd5e1] bg-white p-4 shadow-sm">
      <FormHeader title={editing ? "编辑账户" : "新增账户"} onClose={onCancel} />

      <MobileInput label="账户名称" value={form.name} onChange={(value) => onChange("name", value)} placeholder="如：微信收款主账户" />
      <MobileSelect
        label="账户类型"
        value={form.account_type}
        onChange={(value) => onChange("account_type", value as AccountType)}
        options={ACCOUNT_TYPES.map((item) => ({ value: item, label: item }))}
      />
      <div className="grid grid-cols-2 gap-2">
        <MobileInput
          label="开户信息"
          value={form.institution_name}
          onChange={(value) => onChange("institution_name", value)}
          placeholder="银行/钱包"
        />
        <MobileInput
          label="持有人"
          value={form.account_holder}
          onChange={(value) => onChange("account_holder", value)}
          placeholder="姓名"
        />
      </div>
      <div className="grid grid-cols-2 gap-2">
        <MobileInput
          label="初始余额"
          value={editing ? "编辑时不修改" : form.initial_balance}
          onChange={(value) => onChange("initial_balance", value)}
          disabled={editing}
          inputMode="decimal"
        />
        <MobileSelect
          label="状态"
          value={form.status}
          onChange={(value) => onChange("status", value as AccountStatus)}
          options={ACCOUNT_STATUSES.map((item) => ({ value: item, label: item }))}
        />
      </div>
      <label className="block space-y-1">
        <span className="text-[12px] font-medium text-[#475569]">备注</span>
        <textarea
          value={form.remark}
          onChange={(event) => onChange("remark", event.target.value)}
          className="min-h-[72px] w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 py-2 text-[13px] outline-none focus:border-[#111827]"
          placeholder="账户用途、限额或注意事项"
        />
      </label>

      {error ? <ErrorText text={error} /> : null}
      <FormActions saving={saving} onCancel={onCancel} onSubmit={onSubmit} submitLabel="保存" />
    </section>
  );
}

function AdjustForm({
  account,
  form,
  error,
  saving,
  onChange,
  onCancel,
  onSubmit,
}: {
  account: Account;
  form: AdjustFormState;
  error: string | null;
  saving: boolean;
  onChange: <K extends keyof AdjustFormState>(key: K, value: AdjustFormState[K]) => void;
  onCancel: () => void;
  onSubmit: () => void;
}) {
  return (
    <section className="space-y-3 rounded-xl border border-[#cbd5e1] bg-white p-4 shadow-sm">
      <FormHeader title="账户调账" onClose={onCancel} />
      <div className="rounded-xl bg-[#f8fafc] px-3 py-2 text-[12px] text-[#64748b]">
        {account.name} · 当前余额 <span className="font-mono text-[#111827]">¥{formatPrice(account.balance)}</span>
      </div>
      <div className="grid grid-cols-2 rounded-xl border border-[#e5e7eb] bg-[#f8fafc] p-1">
        {(["收入", "支出"] as AccountTransactionEntryType[]).map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => onChange("entry_type", item)}
            className={cn(
              "h-9 rounded-lg text-[13px] font-medium",
              form.entry_type === item ? "bg-[#111827] text-white" : "text-[#475569]"
            )}
          >
            {item === "收入" ? "加款" : "减款"}
          </button>
        ))}
      </div>
      <MobileInput
        label="金额"
        value={form.amount}
        onChange={(value) => onChange("amount", value)}
        placeholder="请输入调账金额"
        inputMode="decimal"
      />
      <label className="block space-y-1">
        <span className="text-[12px] font-medium text-[#475569]">原因</span>
        <textarea
          value={form.remark}
          onChange={(event) => onChange("remark", event.target.value)}
          className="min-h-[72px] w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 py-2 text-[13px] outline-none focus:border-[#111827]"
          placeholder="调账原因"
        />
      </label>
      {error ? <ErrorText text={error} /> : null}
      <FormActions saving={saving} onCancel={onCancel} onSubmit={onSubmit} submitLabel="确认调账" />
    </section>
  );
}

function AccountCard({
  account,
  selected,
  onSelect,
  onEdit,
  onAdjust,
}: {
  account: Account;
  selected: boolean;
  onSelect: () => void;
  onEdit: () => void;
  onAdjust: () => void;
}) {
  return (
    <article className={cn("rounded-xl border bg-white p-4", selected ? "border-[#111827]" : "border-[#e5e7eb]")}>
      <button type="button" onClick={onSelect} className="block w-full text-left">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="truncate text-[15px] font-semibold text-[#111827]">{account.name}</div>
            <div className="mt-1 flex flex-wrap gap-1.5">
              <Pill label={account.account_type} tone="neutral" />
              <Pill label={account.status} tone={account.status === "启用" ? "success" : "danger"} />
            </div>
          </div>
          <div className="text-right">
            <div className="text-[11px] text-[#64748b]">余额</div>
            <div className="font-mono text-[16px] font-semibold text-[#111827]">¥{formatPrice(account.balance)}</div>
          </div>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2">
          <Info label="开户信息" value={account.institution_name || "未填写"} />
          <Info label="持有人" value={account.account_holder || "未填写"} />
        </div>
        {account.remark ? <div className="mt-3 text-[12px] text-[#64748b]">备注：{account.remark}</div> : null}
      </button>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <button
          type="button"
          onClick={onAdjust}
          className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-[#111827] text-[13px] font-medium text-white"
        >
          <SlidersHorizontal size={14} />
          调账
        </button>
        <button
          type="button"
          onClick={onEdit}
          className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl border border-[#e5e7eb] text-[13px] font-medium text-[#475569]"
        >
          <Edit3 size={14} />
          编辑
        </button>
      </div>
    </article>
  );
}

function TransactionCard({ transaction }: { transaction: AccountTransaction }) {
  const income = transaction.entry_type === "收入";

  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="font-mono text-[12px] font-semibold text-[#111827]">{transaction.transaction_no}</div>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {transaction.source_no || transaction.source_type} · {formatDate(transaction.occurred_at)}
          </div>
        </div>
        <div className={cn("font-mono text-[15px] font-semibold", income ? "text-[#166534]" : "text-[#b91c1c]")}>
          {income ? "+" : "-"}¥{formatPrice(transaction.amount)}
        </div>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Info label="变动前" value={`¥${formatPrice(transaction.balance_before)}`} />
        <Info label="变动后" value={`¥${formatPrice(transaction.balance_after)}`} />
      </div>
      {transaction.counterparty_name || transaction.remark ? (
        <div className="mt-3 text-[12px] text-[#64748b]">
          {[transaction.counterparty_name, transaction.remark].filter(Boolean).join(" · ")}
        </div>
      ) : null}
    </article>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f8fafc] px-2 py-2">
      <div className="text-[11px] text-[#64748b]">{label}</div>
      <div className="mt-1 break-words text-[12px] font-medium text-[#111827]">{value}</div>
    </div>
  );
}

function FormHeader({ title, onClose }: { title: string; onClose: () => void }) {
  return (
    <div className="flex items-center justify-between">
      <h2 className="text-[16px] font-semibold text-[#111827]">{title}</h2>
      <button type="button" onClick={onClose} className="rounded-lg p-2 text-[#64748b]">
        <X size={17} />
      </button>
    </div>
  );
}

function FormActions({
  saving,
  onCancel,
  onSubmit,
  submitLabel,
}: {
  saving: boolean;
  onCancel: () => void;
  onSubmit: () => void;
  submitLabel: string;
}) {
  return (
    <div className="grid grid-cols-2 gap-2">
      <button
        type="button"
        onClick={onCancel}
        className="h-10 rounded-xl border border-[#e5e7eb] text-[13px] font-medium text-[#475569]"
      >
        取消
      </button>
      <button
        type="button"
        onClick={onSubmit}
        disabled={saving}
        className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-[#111827] text-[13px] font-medium text-white disabled:opacity-60"
      >
        {saving ? <Loader2 size={15} className="animate-spin" /> : null}
        {submitLabel}
      </button>
    </div>
  );
}

function MobileInput({
  label,
  value,
  onChange,
  placeholder,
  inputMode,
  disabled = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  inputMode?: React.HTMLAttributes<HTMLInputElement>["inputMode"];
  disabled?: boolean;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-[12px] font-medium text-[#475569]">{label}</span>
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        inputMode={inputMode}
        disabled={disabled}
        className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827] disabled:text-[#94a3b8]"
        placeholder={placeholder}
      />
    </label>
  );
}

function MobileSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-[12px] font-medium text-[#475569]">{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
      >
        {options.map((item) => (
          <option key={item.value} value={item.value}>
            {item.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function Pill({ label, tone }: { label: string; tone: "neutral" | "success" | "danger" }) {
  return (
    <span
      className={cn(
        "rounded-full px-2 py-1 text-[11px] font-medium",
        tone === "neutral" && "bg-[#f1f5f9] text-[#475569]",
        tone === "success" && "bg-[#dcfce7] text-[#166534]",
        tone === "danger" && "bg-[#fee2e2] text-[#991b1b]"
      )}
    >
      {label}
    </span>
  );
}

function ErrorText({ text }: { text: string }) {
  return <div className="rounded-lg bg-[#fef2f2] px-3 py-2 text-[12px] text-[#b91c1c]">{text}</div>;
}

function LoadingState({ text }: { text: string }) {
  return (
    <div className="flex items-center justify-center rounded-xl border border-[#e5e7eb] bg-white px-4 py-8 text-[13px] text-[#64748b]">
      <Loader2 size={16} className="mr-2 animate-spin" />
      {text}
    </div>
  );
}

function EmptyState({ text }: { text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-[#cbd5e1] bg-white px-4 py-8 text-center text-[13px] text-[#64748b]">
      {text}
    </div>
  );
}

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-xl border border-[#e5e7eb] bg-white p-4 text-center">
      <Wallet size={24} className="mx-auto text-[#64748b]" />
      <div className="mt-2 text-[14px] font-semibold text-[#111827]">{title}</div>
      <div className="mx-auto mt-1 max-w-[280px] text-[12px] leading-5 text-[#64748b]">{text}</div>
    </div>
  );
}

function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  });
}
