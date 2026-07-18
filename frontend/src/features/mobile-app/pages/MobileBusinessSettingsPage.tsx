"use client";

import { AlertTriangle, Loader2, Save, SlidersHorizontal } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import {
  useCompanySettings,
  useUpdateCompanySettings,
} from "@/features/admin/hooks/useCompanySettings";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";

function toMultilineValue(items: string[]) {
  return items.join("\n");
}

function fromMultilineValue(value: string) {
  return value
    .split("\n")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function MobileBusinessSettingsPage() {
  const { user } = useAuth();
  const canManageSettings = hasPermission(user, "business_settings.manage");
  const settingsQuery = useCompanySettings(canManageSettings);
  const updateMutation = useUpdateCompanySettings();
  const [defaultStockWarning, setDefaultStockWarning] = useState("10");
  const [incomeCategories, setIncomeCategories] = useState("");
  const [expenseCategories, setExpenseCategories] = useState("");
  const [paymentMethods, setPaymentMethods] = useState("");

  useEffect(() => {
    if (!settingsQuery.data) return;
    setDefaultStockWarning(String(settingsQuery.data.default_stock_warning));
    setIncomeCategories(toMultilineValue(settingsQuery.data.finance_income_categories));
    setExpenseCategories(toMultilineValue(settingsQuery.data.finance_expense_categories));
    setPaymentMethods(toMultilineValue(settingsQuery.data.finance_payment_methods));
  }, [settingsQuery.data]);

  const preview = useMemo(
    () => ({
      income: fromMultilineValue(incomeCategories),
      expense: fromMultilineValue(expenseCategories),
      payment: fromMultilineValue(paymentMethods),
    }),
    [expenseCategories, incomeCategories, paymentMethods]
  );

  async function handleSave() {
    const parsedWarning = Number(defaultStockWarning);
    if (!Number.isFinite(parsedWarning) || parsedWarning < 0) {
      toast.error("库存预警值不能小于 0");
      return;
    }

    await updateMutation.mutateAsync({
      default_stock_warning: Math.floor(parsedWarning),
      finance_income_categories: preview.income,
      finance_expense_categories: preview.expense,
      finance_payment_methods: preview.payment,
    });
  }

  if (!canManageSettings) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice title="暂无经营设置权限" text="请联系管理员开通经营设置权限后再维护参数。" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">经营设置</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">维护库存预警和财务字典</div>
        </div>
        <div className="rounded-full bg-[#eef2ff] p-2 text-[#3730a3]">
          <SlidersHorizontal size={18} />
        </div>
      </header>

      {settingsQuery.isLoading ? (
        <div className="flex items-center justify-center rounded-xl border border-[#e5e7eb] bg-white py-8 text-[13px] text-[#64748b]">
          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
          同步经营参数中
        </div>
      ) : settingsQuery.isError ? (
        <Notice title="经营参数加载失败" text="请稍后重试，或检查当前账号权限。" />
      ) : (
        <>
          <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
            <SectionTitle title="默认库存预警" />
            <label className="block space-y-1.5">
              <span className="text-[12px] font-medium text-[#475569]">低于该数量时提示补货</span>
              <input
                type="number"
                min="0"
                inputMode="numeric"
                value={defaultStockWarning}
                onChange={(event) => setDefaultStockWarning(event.target.value)}
                className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
              />
            </label>
          </section>

          <DictionarySection
            title="收入分类"
            text="每行一个收入分类"
            value={incomeCategories}
            onChange={setIncomeCategories}
            preview={preview.income}
          />
          <DictionarySection
            title="支出分类"
            text="每行一个支出分类"
            value={expenseCategories}
            onChange={setExpenseCategories}
            preview={preview.expense}
          />
          <DictionarySection
            title="支付方式"
            text="每行一个支付方式"
            value={paymentMethods}
            onChange={setPaymentMethods}
            preview={preview.payment}
          />

          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={updateMutation.isPending}
            className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-[#111827] text-[13px] font-semibold text-white disabled:opacity-60"
          >
            {updateMutation.isPending ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}
            保存经营设置
          </button>
        </>
      )}
    </div>
  );
}

function SectionTitle({ title }: { title: string }) {
  return <div className="text-[14px] font-semibold text-[#111827]">{title}</div>;
}

function DictionarySection({
  title,
  text,
  value,
  onChange,
  preview,
}: {
  title: string;
  text: string;
  value: string;
  onChange: (value: string) => void;
  preview: string[];
}) {
  return (
    <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
      <SectionTitle title={title} />
      <label className="block space-y-1.5">
        <span className="text-[12px] font-medium text-[#475569]">{text}</span>
        <textarea
          rows={5}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          className="w-full resize-none rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 py-2 text-[13px] outline-none focus:border-[#111827]"
        />
      </label>
      <div className="flex flex-wrap gap-1.5">
        {preview.length > 0 ? (
          preview.map((item) => (
            <span key={item} className="rounded-full bg-[#f8fafc] px-2 py-1 text-[11px] text-[#475569]">
              {item}
            </span>
          ))
        ) : (
          <span className="rounded-full bg-[#f8fafc] px-2 py-1 text-[11px] text-[#94a3b8]">暂无条目</span>
        )}
      </div>
    </section>
  );
}

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-[#cbd5e1] bg-white px-5 py-8 text-center">
      <AlertTriangle className="mx-auto h-5 w-5 text-[#94a3b8]" />
      <div className="mt-2 text-[13px] font-semibold text-[#111827]">{title}</div>
      <div className="mt-1 text-[12px] leading-5 text-[#64748b]">{text}</div>
    </div>
  );
}
