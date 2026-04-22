"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowDownLeft, ArrowUpRight, Landmark, Loader2, Pencil, Plus, Search, Wallet, X } from "lucide-react";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import {
  useAccounts,
  useAccountStats,
  useAccountTransactions,
  useAdjustAccount,
  useCreateAccount,
  useUpdateAccount,
} from "@/lib/hooks/useAccounts";
import { formatPrice } from "@/lib/utils";
import type {
  Account,
  AccountPayload,
  AccountStatus,
  AccountTransactionEntryType,
  AccountType,
} from "@/types/account";

const ACCOUNT_TYPES: AccountType[] = ["银行卡", "微信", "支付宝", "现金", "其他"];
const ACCOUNT_STATUSES: AccountStatus[] = ["启用", "停用"];

type WalletDialogState =
  | { open: false; account: null }
  | { open: true; account: Account | null };

type AdjustDialogState =
  | { open: false; account: null }
  | { open: true; account: Account };

export default function AccountsPage() {
  const [walletSearchInput, setWalletSearchInput] = useState("");
  const [walletSearch, setWalletSearch] = useState("");
  const [walletDialog, setWalletDialog] = useState<WalletDialogState>({ open: false, account: null });
  const [adjustDialog, setAdjustDialog] = useState<AdjustDialogState>({ open: false, account: null });
  const [selectedAccountId, setSelectedAccountId] = useState<string | undefined>(undefined);

  const { data: accountData, isLoading: accountsLoading } = useAccounts(walletSearch);
  const { data: accountStats } = useAccountStats();
  const { data: transactionData, isLoading: transactionsLoading } = useAccountTransactions(selectedAccountId);
  const createAccountMutation = useCreateAccount();
  const updateAccountMutation = useUpdateAccount();
  const adjustAccountMutation = useAdjustAccount();

  const accounts = useMemo(() => accountData?.items ?? [], [accountData]);
  const selectedAccount = accounts.find((item) => item.id === selectedAccountId) ?? accounts[0] ?? null;
  const transactions = transactionData?.items ?? [];

  useEffect(() => {
    if (!selectedAccountId && accounts[0]) {
      setSelectedAccountId(accounts[0].id);
      return;
    }
    if (selectedAccountId && !accounts.some((item) => item.id === selectedAccountId)) {
      setSelectedAccountId(accounts[0]?.id);
    }
  }, [accounts, selectedAccountId]);

  async function handleWalletSubmit(payload: AccountPayload) {
    if (walletDialog.account) {
      await updateAccountMutation.mutateAsync({ id: walletDialog.account.id, payload });
    } else {
      await createAccountMutation.mutateAsync(payload);
    }
    setWalletDialog({ open: false, account: null });
  }

  async function handleAdjustSubmit(account: Account, payload: { entry_type: AccountTransactionEntryType; amount: number; remark?: string }) {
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
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <h1 className="text-sm font-semibold text-gray-900">资金账户</h1>
        <button
          onClick={() => setWalletDialog({ open: true, account: null })}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700"
        >
          <Plus size={16} />
          新建账户
        </button>
      </header>

      <div className="flex-1 overflow-auto px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
        <div className="grid gap-4 md:grid-cols-4">
          <WalletStatCard icon={Wallet} label="账户总余额" value={formatPrice(Number(accountStats?.total_balance ?? 0))} />
          <WalletStatCard icon={Landmark} label="启用账户" value={String(accountStats?.enabled_accounts ?? 0)} />
          <WalletStatCard icon={ArrowDownLeft} label="本月流入" value={formatPrice(Number(accountStats?.month_income ?? 0))} />
          <WalletStatCard icon={ArrowUpRight} label="本月流出" value={formatPrice(Number(accountStats?.month_expense ?? 0))} />
        </div>

        <div className="mt-5 rounded-2xl border border-gray-100 bg-white p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-gray-500">搜索账户</label>
              <div className="relative">
                <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input
                  value={walletSearchInput}
                  onChange={(e) => setWalletSearchInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && setWalletSearch(walletSearchInput.trim())}
                  placeholder="账户名称 / 类型 / 开户信息"
                  className="h-10 w-full rounded-xl border border-gray-200 pl-9 pr-3 text-sm sm:w-72"
                />
              </div>
            </div>
            <button onClick={() => setWalletSearch(walletSearchInput.trim())} className="rounded-xl bg-gray-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-black">
              搜索
            </button>
          </div>
        </div>

        <div className="mt-5 grid gap-5 xl:grid-cols-[1.1fr_1fr]">
          <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white">
            <div className="border-b border-gray-100 px-5 py-4 text-sm font-semibold text-gray-900">账户列表</div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-sm">
                <thead className="bg-gray-50 text-xs text-gray-500">
                  <tr>
                    <th className="px-4 py-3 text-left font-medium">账户</th>
                    <th className="px-4 py-3 text-left font-medium">类型</th>
                    <th className="px-4 py-3 text-left font-medium">开户信息</th>
                    <th className="px-4 py-3 text-right font-medium">余额</th>
                    <th className="px-4 py-3 text-left font-medium">状态</th>
                    <th className="px-4 py-3 text-right font-medium">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {accountsLoading ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-16 text-center text-gray-400">
                        <Loader2 size={20} className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : accounts.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-16 text-center text-sm text-gray-400">暂无资金账户</td>
                    </tr>
                  ) : (
                    accounts.map((row) => (
                      <tr
                        key={row.id}
                        onClick={() => setSelectedAccountId(row.id)}
                        className={`cursor-pointer border-t border-gray-100 ${selectedAccount?.id === row.id ? "bg-blue-50/60" : "bg-white"}`}
                      >
                        <td className="px-4 py-4">
                          <div className="font-medium text-gray-900">{row.name}</div>
                          <div className="mt-1 text-xs text-gray-400">{row.account_no}</div>
                        </td>
                        <td className="px-4 py-4 text-gray-600">{row.account_type}</td>
                        <td className="px-4 py-4 text-gray-600">{row.institution_name || row.account_holder || "—"}</td>
                        <td className="px-4 py-4 text-right font-medium text-gray-900">{formatPrice(Number(row.balance))}</td>
                        <td className="px-4 py-4">
                          <span className={`rounded-full border px-2.5 py-1 text-xs font-medium ${row.status === "启用" ? "border-green-200 bg-green-50 text-green-700" : "border-gray-200 bg-gray-100 text-gray-600"}`}>
                            {row.status}
                          </span>
                        </td>
                        <td className="px-4 py-4">
                          <div className="flex justify-end gap-2">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                setAdjustDialog({ open: true, account: row });
                              }}
                              className="rounded-lg border border-blue-200 px-3 py-1.5 text-xs font-medium text-blue-600 transition hover:bg-blue-50"
                            >
                              调账
                            </button>
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                setWalletDialog({ open: true, account: row });
                              }}
                              className="rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 transition hover:bg-gray-50"
                            >
                              <Pencil size={14} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white">
            <div className="border-b border-gray-100 px-5 py-4">
              <div className="text-sm font-semibold text-gray-900">
                {selectedAccount ? `${selectedAccount.name} · 账户流水` : "账户流水"}
              </div>
              <div className="mt-1 text-xs text-gray-500">
                {selectedAccount ? `当前余额 ${formatPrice(Number(selectedAccount.balance))}` : "选择左侧账户后查看流水"}
              </div>
            </div>
            <div className="max-h-[560px] overflow-auto px-5 py-4">
              {transactionsLoading ? (
                <div className="py-16 text-center text-gray-400">
                  <Loader2 size={20} className="mx-auto animate-spin" />
                </div>
              ) : !selectedAccount ? (
                <div className="py-16 text-center text-sm text-gray-400">暂无选中账户</div>
              ) : transactions.length === 0 ? (
                <div className="py-16 text-center text-sm text-gray-400">该账户暂无流水</div>
              ) : (
                <div className="space-y-3">
                  {transactions.map((row) => (
                    <div key={row.id} className="rounded-2xl border border-gray-100 bg-gray-50 px-4 py-3">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="text-sm font-medium text-gray-900">{row.source_type}</div>
                          <div className="mt-1 text-xs text-gray-500">
                            {row.source_no || row.transaction_no}
                            {row.counterparty_name ? ` · ${row.counterparty_name}` : ""}
                          </div>
                        </div>
                        <div className={`text-sm font-semibold ${row.entry_type === "收入" ? "text-green-600" : "text-red-600"}`}>
                          {row.entry_type === "收入" ? "+" : "-"}
                          {formatPrice(Number(row.amount))}
                        </div>
                      </div>
                      <div className="mt-3 flex items-center justify-between text-xs text-gray-500">
                        <span>{new Date(row.occurred_at).toLocaleString("zh-CN")}</span>
                        <span>余额 {formatPrice(Number(row.balance_after))}</span>
                      </div>
                      {row.remark ? <div className="mt-2 text-xs text-gray-500">{row.remark}</div> : null}
                    </div>
                  ))}
                </div>
              )}
            </div>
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
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/40 px-4 py-6">
      <div className="flex min-h-full items-center justify-center">
        <div className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
          <div className="flex items-start justify-between border-b border-gray-100 px-6 py-5">
            <div>
              <div className="text-xl font-semibold text-gray-900">{account ? "编辑资金账户" : "新建资金账户"}</div>
              <div className="mt-1 text-sm text-gray-500">银行卡、微信、支付宝等都作为独立账户管理，余额按流水自动计算。</div>
            </div>
            <button
              onClick={onClose}
              aria-label="关闭资金账户弹窗"
              className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
            >
              <X size={18} />
            </button>
          </div>
          <div className="overflow-auto px-6 py-5">
            <div className="grid gap-4 md:grid-cols-2">
              <Field label="账户名称">
                <input value={name} onChange={(e) => setName(e.target.value)} className="h-11 rounded-xl border border-gray-200 px-3 text-sm" />
              </Field>
              <Field label="账户类型">
                <PortalDropdown value={accountType} onChange={(value) => setAccountType(value as AccountType)} options={ACCOUNT_TYPES.map((item) => ({ value: item, label: item }))} />
              </Field>
              <Field label="开户信息">
                <input value={institutionName} onChange={(e) => setInstitutionName(e.target.value)} placeholder="如：招商银行 / 微信钱包" className="h-11 rounded-xl border border-gray-200 px-3 text-sm" />
              </Field>
              <Field label="账户持有人">
                <input value={accountHolder} onChange={(e) => setAccountHolder(e.target.value)} className="h-11 rounded-xl border border-gray-200 px-3 text-sm" />
              </Field>
              <Field label="初始余额">
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={initialBalance}
                  onChange={(e) => setInitialBalance(e.target.value)}
                  disabled={Boolean(account)}
                  className="h-11 rounded-xl border border-gray-200 px-3 text-sm disabled:bg-gray-50"
                />
              </Field>
              <Field label="状态">
                <PortalDropdown value={status} onChange={(value) => setStatus(value as AccountStatus)} options={ACCOUNT_STATUSES.map((item) => ({ value: item, label: item }))} />
              </Field>
              <Field label="备注">
                <textarea value={remark} onChange={(e) => setRemark(e.target.value)} rows={4} className="min-h-[112px] rounded-xl border border-gray-200 px-3 py-3 text-sm md:col-span-2" />
              </Field>
            </div>
          </div>
          <div className="flex justify-end gap-3 border-t border-gray-100 px-6 py-4">
            <button onClick={onClose} className="rounded-xl border border-gray-200 px-4 py-2 text-sm text-gray-700">取消</button>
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
              className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
            >
              {busy ? <Loader2 size={16} className="animate-spin" /> : null}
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
  onSubmit: (account: Account, payload: { entry_type: AccountTransactionEntryType; amount: number; remark?: string }) => Promise<void>;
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
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/40 px-4 py-6">
      <div className="flex min-h-full items-center justify-center">
        <div className="flex max-h-[92vh] w-full max-w-lg flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
          <div className="flex items-start justify-between border-b border-gray-100 px-6 py-5">
            <div>
              <div className="text-xl font-semibold text-gray-900">账户调账</div>
              <div className="mt-1 text-sm text-gray-500">{account.name} 当前余额 {formatPrice(Number(account.balance))}</div>
            </div>
            <button
              onClick={onClose}
              aria-label="关闭调账弹窗"
              className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
            >
              <X size={18} />
            </button>
          </div>
          <div className="overflow-auto px-6 py-5">
            <div className="grid gap-4">
              <Field label="调整方向">
                <PortalDropdown value={entryType} onChange={(value) => setEntryType(value as AccountTransactionEntryType)} options={[{ value: "收入", label: "收入加款" }, { value: "支出", label: "支出减款" }]} />
              </Field>
              <Field label="金额">
                <input type="number" min="0" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} className="h-11 rounded-xl border border-gray-200 px-3 text-sm" />
              </Field>
              <Field label="备注">
                <textarea value={remark} onChange={(e) => setRemark(e.target.value)} rows={4} className="min-h-[112px] rounded-xl border border-gray-200 px-3 py-3 text-sm" />
              </Field>
            </div>
          </div>
          <div className="flex justify-end gap-3 border-t border-gray-100 px-6 py-4">
            <button onClick={onClose} className="rounded-xl border border-gray-200 px-4 py-2 text-sm text-gray-700">取消</button>
            <button
              onClick={() => void onSubmit(account, { entry_type: entryType, amount: Number(amount), remark: remark || undefined })}
              disabled={busy}
              className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
            >
              {busy ? <Loader2 size={16} className="animate-spin" /> : null}
              确认
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </div>
  );
}

function WalletStatCard({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Wallet;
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
