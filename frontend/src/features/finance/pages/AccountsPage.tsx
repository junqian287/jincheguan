"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Landmark,
  Loader2,
  Pencil,
  Plus,
  Search,
  Wallet,
  X,
} from "lucide-react";
import {
  type Account,
  type AccountPayload,
  type AccountStatus,
  type AccountTransactionEntryType,
  type AccountType,
  useAccounts,
  useAccountStats,
  useAccountTransactions,
  useAdjustAccount,
  useCreateAccount,
  useUpdateAccount,
} from "@/features/finance";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { PortalDropdown } from "@/shared/ui";
import { formatPrice } from "@/shared/lib/utils";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";

const ACCOUNT_TYPES: AccountType[] = ["银行卡", "微信", "支付宝", "现金", "其他"];
const ACCOUNT_STATUSES: AccountStatus[] = ["启用", "停用"];

type WalletDialogState =
  | { open: false; account: null }
  | { open: true; account: Account | null };

type AdjustDialogState =
  | { open: false; account: null }
  | { open: true; account: Account };

export default function AccountsPage() {
  const [walletSearchInput, setWalletSearchInput] = usePersistentPageState("accounts.searchInput", "");
  const [walletSearch, setWalletSearch] = usePersistentPageState("accounts.search", "");
  const [walletDialog, setWalletDialog] = useState<WalletDialogState>({ open: false, account: null });
  const [adjustDialog, setAdjustDialog] = useState<AdjustDialogState>({ open: false, account: null });
  const [selectedAccountId, setSelectedAccountId] = usePersistentPageState<string | undefined>(
    "accounts.selectedAccountId",
    undefined
  );

  const { data: accountData, isLoading: accountsLoading } = useAccounts(walletSearch);
  const { data: accountStats } = useAccountStats();
  const { data: transactionData, isLoading: transactionsLoading } = useAccountTransactions(selectedAccountId);
  const createAccountMutation = useCreateAccount();
  const updateAccountMutation = useUpdateAccount();
  const adjustAccountMutation = useAdjustAccount();

  const accounts = useMemo(() => accountData?.items ?? [], [accountData]);
  const selectedAccount = accounts.find((item) => item.id === selectedAccountId) ?? accounts[0] ?? null;
  const transactions = transactionData?.items ?? [];
  const assistantContextAccount = adjustDialog.open
    ? adjustDialog.account
    : walletDialog.open
      ? walletDialog.account
      : selectedAccount;

  useEffect(() => {
    if (!selectedAccountId && accounts[0]) {
      setSelectedAccountId(accounts[0].id);
      return;
    }
    if (selectedAccountId && !accounts.some((item) => item.id === selectedAccountId)) {
      setSelectedAccountId(accounts[0]?.id);
    }
  }, [accounts, selectedAccountId, setSelectedAccountId]);

  useEffect(() => {
    if (!assistantContextAccount) return undefined;

    return setAssistantPageContextOverride({
      resource_type: "account",
      resource_id: assistantContextAccount.id,
      filters: {
        account_id: assistantContextAccount.id,
        account_name: assistantContextAccount.name,
        account: assistantContextAccount.name,
        name: assistantContextAccount.name,
        account_type: assistantContextAccount.account_type,
        status: assistantContextAccount.status,
      },
    });
  }, [assistantContextAccount]);

  async function handleWalletSubmit(payload: AccountPayload) {
    if (walletDialog.account) {
      await updateAccountMutation.mutateAsync({ id: walletDialog.account.id, payload });
    } else {
      await createAccountMutation.mutateAsync(payload);
    }
    setWalletDialog({ open: false, account: null });
  }

  async function handleAdjustSubmit(
    account: Account,
    payload: { entry_type: AccountTransactionEntryType; amount: number; remark?: string },
  ) {
    await adjustAccountMutation.mutateAsync({
      id: account.id,
      payload: {
        ...payload,
        occurred_at: new Date().toISOString(),
      },
    });
    setAdjustDialog({ open: false, account: null });
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header */}
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <h1 className="text-4xl tracking-tight">账户钱包</h1>
        </div>
        <button
          onClick={() => setWalletDialog({ open: true, account: null })}
          className="btn-ink whitespace-nowrap"
        >
          <Plus size={14} />
          新建账户
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          {/* Stat strip */}
          <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              icon={<Wallet size={12} />}
              label="账户总余额"
              value={formatPrice(Number(accountStats?.total_balance ?? 0))}
              tone="ink"
            />
            <StatCard
              icon={<Landmark size={12} />}
              label="启用账户"
              value={String(accountStats?.enabled_accounts ?? 0)}
              tone="muted"
            />
            <StatCard
              icon={<ArrowDownLeft size={12} />}
              label="本月流入"
              value={formatPrice(Number(accountStats?.month_income ?? 0))}
              tone="success"
            />
            <StatCard
              icon={<ArrowUpRight size={12} />}
              label="本月流出"
              value={formatPrice(Number(accountStats?.month_expense ?? 0))}
              tone="danger"
            />
          </section>

          {/* Search bar */}
          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <div className="flex flex-col gap-1.5">
                <label className="label-caps">搜索账户</label>
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-subtle)" }}
                  />
                  <input
                    value={walletSearchInput}
                    onChange={(e) => setWalletSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && setWalletSearch(walletSearchInput.trim())}
                    placeholder="账户名称 / 类型 / 开户信息"
                    className="input-ink w-72 pr-8"
                  />
                </div>
              </div>
              <button
                onClick={() => setWalletSearch(walletSearchInput.trim())}
                className="btn-ink self-end"
              >
                <Search size={13} />
                搜索
              </button>
            </div>
          </section>

          {/* Master / detail */}
          <div className="grid gap-5 xl:grid-cols-[1.15fr_1fr]">
            {/* Accounts table */}
            <section className="card-flat overflow-hidden">
              <header
                className="flex items-center justify-between px-5 py-4"
                style={{ borderBottom: "1px solid var(--color-hairline)" }}
              >
                <div className="flex items-center gap-2">
                  <span className="label-caps">
                    <span className="font-mono mr-2">01</span>
                    账户列表
                  </span>
                </div>
                <span className="text-[11px] font-mono" style={{ color: "var(--color-ink-subtle)" }}>
                  {accounts.length} 个账户
                </span>
              </header>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-[13px]">
                  <thead>
                    <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                      <TH>账户</TH>
                      <TH>类型</TH>
                      <TH>开户信息</TH>
                      <TH align="right">余额</TH>
                      <TH>状态</TH>
                      <TH align="right">操作</TH>
                    </tr>
                  </thead>
                  <tbody>
                    {accountsLoading ? (
                      <tr>
                        <td colSpan={6} className="px-4 py-20 text-center">
                          <Loader2
                            size={18}
                            className="mx-auto animate-spin"
                            style={{ color: "var(--color-ink-subtle)" }}
                          />
                        </td>
                      </tr>
                    ) : accounts.length === 0 ? (
                      <tr>
                        <td
                          colSpan={6}
                          className="px-4 py-20 text-center text-[13px]"
                          style={{ color: "var(--color-ink-subtle)" }}
                        >
                          暂无资金账户
                        </td>
                      </tr>
                    ) : (
                      accounts.map((row) => {
                        const selected = selectedAccount?.id === row.id;
                        return (
                          <tr
                            key={row.id}
                            onClick={() => setSelectedAccountId(row.id)}
                            className="cursor-pointer transition-colors"
                            style={{
                              borderTop: "1px solid var(--color-hairline)",
                              backgroundColor: selected
                                ? "var(--color-accent-wash)"
                                : "transparent",
                            }}
                            onMouseEnter={(e) => {
                              if (!selected)
                                e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                            }}
                            onMouseLeave={(e) => {
                              if (!selected) e.currentTarget.style.backgroundColor = "transparent";
                            }}
                          >
                            <TD>
                              <div style={{ color: "var(--color-ink)", fontWeight: 500 }}>
                                {row.name}
                              </div>
                              <div
                                className="mt-1 text-[11px] font-mono"
                                style={{ color: "var(--color-ink-subtle)" }}
                              >
                                {row.account_no}
                              </div>
                            </TD>
                            <TD>
                              <span className="pill">{row.account_type}</span>
                            </TD>
                            <TD muted>{row.institution_name || row.account_holder || "—"}</TD>
                            <TD align="right" mono>
                              <span style={{ color: "var(--color-ink)", fontWeight: 500 }}>
                                {formatPrice(Number(row.balance))}
                              </span>
                            </TD>
                            <TD>
                              <span
                                className={row.status === "启用" ? "pill pill-success" : "pill"}
                              >
                                <span className="dot" />
                                {row.status}
                              </span>
                            </TD>
                            <TD align="right">
                              <div className="flex justify-end gap-2">
                                <button
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setAdjustDialog({ open: true, account: row });
                                  }}
                                  className="btn-ghost h-7 px-2 text-[12px]"
                                  style={{ color: "var(--color-accent-pressed)" }}
                                >
                                  调账
                                </button>
                                <button
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setWalletDialog({ open: true, account: row });
                                  }}
                                  className="btn-ghost h-7 w-7 p-0"
                                  aria-label="编辑"
                                >
                                  <Pencil size={13} />
                                </button>
                              </div>
                            </TD>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Transactions */}
            <section className="card-flat overflow-hidden">
              <header
                className="px-5 py-4"
                style={{ borderBottom: "1px solid var(--color-hairline)" }}
              >
                <div className="flex items-center justify-between">
                  <span className="label-caps">
                    <span className="font-mono mr-2">02</span>
                    账户流水
                  </span>
                  {selectedAccount ? (
                    <span
                      className="text-[11px] font-mono"
                      style={{ color: "var(--color-ink-subtle)" }}
                    >
                      {transactions.length} 条记录
                    </span>
                  ) : null}
                </div>
                <div className="mt-2">
                  <div className="text-[15px] font-medium tracking-tight">
                    {selectedAccount ? selectedAccount.name : "未选择账户"}
                  </div>
                  <div
                    className="mt-0.5 text-[12px]"
                    style={{ color: "var(--color-ink-muted)" }}
                  >
                    {selectedAccount
                      ? `当前余额 ${formatPrice(Number(selectedAccount.balance))}`
                      : "选择左侧账户后查看流水"}
                  </div>
                </div>
              </header>
              <div className="max-h-[560px] overflow-auto px-5 py-4">
                {transactionsLoading ? (
                  <div className="py-16 text-center">
                    <Loader2
                      size={18}
                      className="mx-auto animate-spin"
                      style={{ color: "var(--color-ink-subtle)" }}
                    />
                  </div>
                ) : !selectedAccount ? (
                  <div
                    className="py-16 text-center text-[13px]"
                    style={{ color: "var(--color-ink-subtle)" }}
                  >
                    请先在左侧选择账户
                  </div>
                ) : transactions.length === 0 ? (
                  <div
                    className="py-16 text-center text-[13px]"
                    style={{ color: "var(--color-ink-subtle)" }}
                  >
                    该账户暂无流水
                  </div>
                ) : (
                  <ol className="space-y-2.5">
                    {transactions.map((row) => {
                      const isIncome = row.entry_type === "收入";
                      return (
                        <li
                          key={row.id}
                          className="rounded-md px-4 py-3 transition-colors"
                          style={{
                            backgroundColor: "var(--color-surface-muted)",
                            boxShadow: "inset 0 0 0 1px var(--color-hairline)",
                          }}
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5">
                                <span
                                  className={
                                    isIncome ? "pill pill-success" : "pill pill-danger"
                                  }
                                >
                                  {row.entry_type}
                                </span>
                                <span
                                  className="text-[13px] font-medium truncate"
                                  style={{ color: "var(--color-ink)" }}
                                >
                                  {row.source_type}
                                </span>
                              </div>
                              <div
                                className="mt-1.5 text-[11px] font-mono truncate"
                                style={{ color: "var(--color-ink-subtle)" }}
                              >
                                {row.source_no || row.transaction_no}
                                {row.counterparty_name ? (
                                  <>
                                    <span
                                      className="mx-1.5"
                                      style={{ color: "var(--color-ink-faint)" }}
                                    >
                                      ·
                                    </span>
                                    <span style={{ color: "var(--color-ink-muted)" }}>
                                      {row.counterparty_name}
                                    </span>
                                  </>
                                ) : null}
                              </div>
                            </div>
                            <div
                              className="text-[15px] font-mono font-medium tabular-nums whitespace-nowrap"
                              style={{
                                color: isIncome
                                  ? "var(--color-success)"
                                  : "var(--color-danger)",
                              }}
                            >
                              {isIncome ? "+" : "−"}
                              {formatPrice(Number(row.amount))}
                            </div>
                          </div>
                          <div
                            className="mt-2.5 flex items-center justify-between text-[11px]"
                            style={{ color: "var(--color-ink-subtle)" }}
                          >
                            <span className="font-mono">
                              {new Date(row.occurred_at).toLocaleString("zh-CN")}
                            </span>
                            <span className="font-mono">
                              余额 {formatPrice(Number(row.balance_after))}
                            </span>
                          </div>
                          {row.remark ? (
                            <div
                              className="mt-2 text-[12px] leading-relaxed"
                              style={{ color: "var(--color-ink-muted)" }}
                            >
                              {row.remark}
                            </div>
                          ) : null}
                        </li>
                      );
                    })}
                  </ol>
                )}
              </div>
            </section>
          </div>
        </div>
      </div>

      <WalletDialog
        open={walletDialog.open}
        account={walletDialog.account}
        busy={createAccountMutation.isPending || updateAccountMutation.isPending}
        onClose={() => setWalletDialog({ open: false, account: null })}
        onSubmit={handleWalletSubmit}
      />
      <AdjustDialog
        open={adjustDialog.open}
        account={adjustDialog.account}
        busy={adjustAccountMutation.isPending}
        onClose={() => setAdjustDialog({ open: false, account: null })}
        onSubmit={handleAdjustSubmit}
      />
    </div>
  );
}

/* --- Subcomponents --- */

function StatCard({
  icon,
  label,
  value,
  tone,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  tone: "ink" | "muted" | "success" | "danger";
}) {
  const iconStyle: Record<string, { bg: string; fg: string }> = {
    ink: { bg: "var(--color-ink)", fg: "hsl(0 0% 100%)" },
    muted: { bg: "var(--color-surface-muted)", fg: "var(--color-ink-muted)" },
    success: { bg: "var(--color-success-wash)", fg: "var(--color-success)" },
    danger: { bg: "var(--color-danger-wash)", fg: "var(--color-danger)" },
  };
  const style = iconStyle[tone];

  return (
    <div className="card-flat p-5">
      <div className="flex items-center justify-between">
        <span className="label-caps">{label}</span>
        <span
          className="flex h-5 w-5 items-center justify-center rounded-sm"
          style={{ backgroundColor: style.bg, color: style.fg }}
        >
          {icon}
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

function WalletDialog({
  open,
  account,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  account: Account | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (payload: AccountPayload) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [accountType, setAccountType] = useState<AccountType>("银行卡");
  const [institutionName, setInstitutionName] = useState("");
  const [accountHolder, setAccountHolder] = useState("");
  const [initialBalance, setInitialBalance] = useState("0");
  const [status, setStatus] = useState<AccountStatus>("启用");
  const [remark, setRemark] = useState("");

  useEffect(() => {
    if (!open) return;
    setName(account?.name ?? "");
    setAccountType(account?.account_type ?? "银行卡");
    setInstitutionName(account?.institution_name ?? "");
    setAccountHolder(account?.account_holder ?? "");
    setInitialBalance("0");
    setStatus(account?.status ?? "启用");
    setRemark(account?.remark ?? "");
  }, [open, account]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 overflow-y-auto px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div className="flex min-h-full items-center justify-center">
        <div
          className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden card-editorial animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-start justify-between px-7 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div>
              <h3 className="text-[19px] font-medium tracking-tight">
                {account ? "编辑资金账户" : "新建资金账户"}
              </h3>
            </div>
            <button
              onClick={onClose}
              aria-label="关闭"
              className="btn-ghost h-8 w-8 p-0 rounded-full"
            >
              <X size={16} />
            </button>
          </div>
          <div className="overflow-auto px-7 py-6">
            <div className="grid gap-5 md:grid-cols-2">
              <Field label="账户名称">
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="如：招商银行 · 主运营"
                  className="input-ink"
                />
              </Field>
              <Field label="账户类型">
                <PortalDropdown
                  value={accountType}
                  onChange={(value) => setAccountType(value as AccountType)}
                  options={ACCOUNT_TYPES.map((item) => ({ value: item, label: item }))}
                  className="h-9 rounded-md"
                />
              </Field>
              <Field label="开户信息">
                <input
                  value={institutionName}
                  onChange={(e) => setInstitutionName(e.target.value)}
                  placeholder="如：招商银行 / 微信钱包"
                  className="input-ink"
                />
              </Field>
              <Field label="账户持有人">
                <input
                  value={accountHolder}
                  onChange={(e) => setAccountHolder(e.target.value)}
                  className="input-ink"
                />
              </Field>
              <Field label="初始余额" hint={account ? "编辑时不可修改 · 通过调账变动" : undefined}>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={initialBalance}
                  onChange={(e) => setInitialBalance(e.target.value)}
                  disabled={Boolean(account)}
                  className="input-ink font-mono"
                  style={
                    account
                      ? {
                          backgroundColor: "var(--color-surface-muted)",
                          color: "var(--color-ink-muted)",
                        }
                      : undefined
                  }
                />
              </Field>
              <Field label="状态">
                <PortalDropdown
                  value={status}
                  onChange={(value) => setStatus(value as AccountStatus)}
                  options={ACCOUNT_STATUSES.map((item) => ({ value: item, label: item }))}
                  className="h-9 rounded-md"
                />
              </Field>
              <Field label="备注" className="md:col-span-2">
                <textarea
                  value={remark}
                  onChange={(e) => setRemark(e.target.value)}
                  rows={4}
                  placeholder="账户说明 / 限额"
                  className="input-ink min-h-24 py-2.5 leading-relaxed"
                  style={{ height: "auto" }}
                />
              </Field>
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
                void onSubmit({
                  name,
                  account_type: accountType,
                  institution_name: institutionName || undefined,
                  account_holder: accountHolder || undefined,
                  initial_balance: Number(initialBalance || 0),
                  status,
                  remark: remark || undefined,
                })
              }
              disabled={busy}
              className="btn-ink disabled:opacity-60"
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : null}
              保存
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function AdjustDialog({
  open,
  account,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  account: Account | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (
    account: Account,
    payload: { entry_type: AccountTransactionEntryType; amount: number; remark?: string },
  ) => Promise<void>;
}) {
  const [entryType, setEntryType] = useState<AccountTransactionEntryType>("收入");
  const [amount, setAmount] = useState("");
  const [remark, setRemark] = useState("");

  useEffect(() => {
    if (!open) return;
    setEntryType("收入");
    setAmount("");
    setRemark("");
  }, [open]);

  if (!open || !account) return null;

  return (
    <div
      className="fixed inset-0 z-50 overflow-y-auto px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div className="flex min-h-full items-center justify-center">
        <div
          className="flex max-h-[92vh] w-full max-w-lg flex-col overflow-hidden card-editorial animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-start justify-between px-7 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div>
              <h3 className="text-[19px] font-medium tracking-tight">账户调账</h3>
              <p
                className="mt-1.5 text-[12px]"
                style={{ color: "var(--color-ink-muted)" }}
              >
                {account.name}
                <span className="mx-1.5" style={{ color: "var(--color-ink-faint)" }}>
                  ·
                </span>
                当前余额{" "}
                <span className="font-mono tabular-nums">
                  {formatPrice(Number(account.balance))}
                </span>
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
          <div className="overflow-auto px-7 py-6">
            <div className="grid gap-5">
              <Field label="调整方向">
                <PortalDropdown
                  value={entryType}
                  onChange={(value) => setEntryType(value as AccountTransactionEntryType)}
                  options={[
                    { value: "收入", label: "收入加款" },
                    { value: "支出", label: "支出减款" },
                  ]}
                  className="h-9 rounded-md"
                />
              </Field>
              <Field label="金额">
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  className="input-ink font-mono"
                />
              </Field>
              <Field label="备注">
                <textarea
                  value={remark}
                  onChange={(e) => setRemark(e.target.value)}
                  rows={4}
                  placeholder="调账原因"
                  className="input-ink min-h-24 py-2.5 leading-relaxed"
                  style={{ height: "auto" }}
                />
              </Field>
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
                void onSubmit(account, {
                  entry_type: entryType,
                  amount: Number(amount),
                  remark: remark || undefined,
                })
              }
              disabled={busy}
              className="btn-ink disabled:opacity-60"
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : null}
              确认
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function Field({
  label,
  hint,
  className,
  children,
}: {
  label: string;
  hint?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <label className={`flex flex-col gap-1.5 ${className ?? ""}`}>
      <span className="label-caps">{label}</span>
      {children}
      {hint ? (
        <span className="text-[11px]" style={{ color: "var(--color-ink-subtle)" }}>
          {hint}
        </span>
      ) : null}
    </label>
  );
}
