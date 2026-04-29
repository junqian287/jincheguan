"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Loader2, X } from "lucide-react";
import { PortalDropdown } from "@/shared/ui";
import { useCreateAccount } from "@/features/finance/hooks/useAccounts";
import type { Account, AccountPayload, AccountType } from "@/features/finance/types/account";

interface AccountQuickCreateDialogProps {
  open: boolean;
  initialName?: string;
  onClose: () => void;
  onCreated: (account: Account) => void;
}

interface AccountQuickCreateForm {
  name: string;
  account_type: AccountType;
  institution_name: string;
  account_holder: string;
  initial_balance: string;
  remark: string;
}

const ACCOUNT_TYPES: AccountType[] = ["银行卡", "微信", "支付宝", "现金", "其他"];

const EMPTY_FORM: AccountQuickCreateForm = {
  name: "",
  account_type: "银行卡",
  institution_name: "",
  account_holder: "",
  initial_balance: "0",
  remark: "",
};

export function AccountQuickCreateDialog({
  open,
  initialName,
  onClose,
  onCreated,
}: AccountQuickCreateDialogProps) {
  const [form, setForm] = useState<AccountQuickCreateForm>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const createMutation = useCreateAccount();

  useEffect(() => {
    if (!open) return;
    setForm({ ...EMPTY_FORM, name: initialName?.trim() ?? "" });
    setFormError(null);
  }, [initialName, open]);

  if (!open) return null;

  const closeDialog = () => {
    if (createMutation.isPending) return;
    onClose();
  };

  function updateForm<K extends keyof AccountQuickCreateForm>(
    key: K,
    value: AccountQuickCreateForm[K]
  ) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit() {
    const name = form.name.trim();
    if (!name) {
      setFormError("请填写账户名称");
      return;
    }

    const initialBalance = Number(form.initial_balance || 0);
    if (!Number.isFinite(initialBalance) || initialBalance < 0) {
      setFormError("初始余额格式不正确");
      return;
    }

    const payload: AccountPayload = {
      name,
      account_type: form.account_type,
      institution_name: form.institution_name.trim() || undefined,
      account_holder: form.account_holder.trim() || undefined,
      initial_balance: initialBalance,
      status: "启用",
      remark: form.remark.trim() || undefined,
    };

    setFormError(null);
    try {
      const account = await createMutation.mutateAsync(payload);
      onCreated(account);
      onClose();
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "收款账户创建失败");
    }
  }

  return (
    <div className="fixed inset-0 z-[140] overflow-y-auto px-4 py-6 animate-fade-in">
      <div
        className="absolute inset-0 backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={closeDialog}
      />
      <div className="relative flex min-h-full items-center justify-center">
        <div
          className="card-editorial flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-center justify-between gap-4 px-6 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div>
              <p className="label-caps mb-1">收款账户</p>
              <h3 className="text-[19px] font-medium tracking-tight">新增收款账户</h3>
            </div>
            <button
              type="button"
              onClick={closeDialog}
              className="btn-ghost h-8 w-8 rounded-full p-0"
              aria-label="关闭新增收款账户"
            >
              <X size={16} />
            </button>
          </div>

          <div className="overflow-auto px-6 py-5">
            <div className="grid gap-4 md:grid-cols-2">
              <QuickCreateField label="账户名称">
                <input
                  value={form.name}
                  onChange={(event) => updateForm("name", event.target.value)}
                  onKeyDown={(event) => event.key === "Enter" && void handleSubmit()}
                  placeholder="如：招商银行 · 主运营"
                  className="input-ink"
                  autoFocus
                />
              </QuickCreateField>
              <QuickCreateField label="账户类型">
                <PortalDropdown
                  value={form.account_type}
                  onChange={(value) => updateForm("account_type", value as AccountType)}
                  options={ACCOUNT_TYPES.map((item) => ({ value: item, label: item }))}
                />
              </QuickCreateField>
              <QuickCreateField label="开户信息">
                <input
                  value={form.institution_name}
                  onChange={(event) => updateForm("institution_name", event.target.value)}
                  placeholder="如：招商银行 / 微信钱包"
                  className="input-ink"
                />
              </QuickCreateField>
              <QuickCreateField label="账户持有人">
                <input
                  value={form.account_holder}
                  onChange={(event) => updateForm("account_holder", event.target.value)}
                  className="input-ink"
                />
              </QuickCreateField>
              <QuickCreateField label="初始余额">
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={form.initial_balance}
                  onChange={(event) => updateForm("initial_balance", event.target.value)}
                  className="input-ink font-mono tabular-nums"
                />
              </QuickCreateField>
              <QuickCreateField label="状态">
                <div
                  className="flex h-11 items-center px-3 text-[13px]"
                  style={{
                    borderRadius: "var(--radius-md)",
                    border: "1px solid var(--color-hairline)",
                    backgroundColor: "var(--color-surface-muted)",
                    color: "var(--color-ink)",
                  }}
                >
                  启用
                </div>
              </QuickCreateField>
              <QuickCreateField label="备注" className="md:col-span-2">
                <textarea
                  value={form.remark}
                  onChange={(event) => updateForm("remark", event.target.value)}
                  placeholder="账户说明 / 限额"
                  className="input-ink min-h-24 py-2.5 leading-relaxed"
                  style={{ height: "auto" }}
                />
              </QuickCreateField>
            </div>
          </div>

          {formError ? (
            <div
              className="px-6 py-3 text-[12px]"
              style={{
                color: "var(--color-danger)",
                borderTop: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-danger-wash)",
              }}
            >
              {formError}
            </div>
          ) : null}

          <div
            className="flex justify-end gap-2 px-6 py-4"
            style={{ borderTop: "1px solid var(--color-hairline)" }}
          >
            <button
              type="button"
              onClick={closeDialog}
              disabled={createMutation.isPending}
              className="btn-outline disabled:opacity-60"
            >
              取消
            </button>
            <button
              type="button"
              onClick={() => void handleSubmit()}
              disabled={createMutation.isPending}
              className="btn-ink disabled:opacity-60"
            >
              {createMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
              保存并选中
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function QuickCreateField({
  label,
  children,
  className,
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={`flex flex-col gap-1.5 ${className ?? ""}`}>
      <span className="label-caps">{label}</span>
      {children}
    </label>
  );
}
