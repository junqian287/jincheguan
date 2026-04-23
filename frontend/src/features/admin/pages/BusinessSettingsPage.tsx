"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Loader2, Save, SlidersHorizontal } from "lucide-react";
import { useAuth } from "@/shared/auth";
import {
  useCompanySettings,
  useUpdateCompanySettings,
} from "@/features/admin/hooks/useCompanySettings";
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

export default function BusinessSettingsPage() {
  const { user } = useAuth();
  const canManage = hasPermission(user, "business_settings.manage");
  const { data, isLoading } = useCompanySettings(canManage);
  const updateMutation = useUpdateCompanySettings();
  const [defaultStockWarning, setDefaultStockWarning] = useState("10");
  const [incomeCategories, setIncomeCategories] = useState("");
  const [expenseCategories, setExpenseCategories] = useState("");
  const [paymentMethods, setPaymentMethods] = useState("");

  useEffect(() => {
    if (!data) return;
    setDefaultStockWarning(String(data.default_stock_warning));
    setIncomeCategories(toMultilineValue(data.finance_income_categories));
    setExpenseCategories(toMultilineValue(data.finance_expense_categories));
    setPaymentMethods(toMultilineValue(data.finance_payment_methods));
  }, [data]);

  const preview = useMemo(
    () => ({
      income: fromMultilineValue(incomeCategories),
      expense: fromMultilineValue(expenseCategories),
      payment: fromMultilineValue(paymentMethods),
    }),
    [expenseCategories, incomeCategories, paymentMethods]
  );

  async function handleSave() {
    await updateMutation.mutateAsync({
      default_stock_warning: Math.max(0, Number(defaultStockWarning || 0)),
      finance_income_categories: preview.income,
      finance_expense_categories: preview.expense,
      finance_payment_methods: preview.payment,
    });
  }

  if (!canManage) {
    return (
      <div className="flex h-full items-center justify-center bg-gray-50 px-8">
        <div className="rounded-2xl border border-amber-200 bg-white px-8 py-10 text-center">
          <div className="text-base font-semibold text-gray-900">无权限访问经营参数</div>
          <div className="mt-2 text-sm text-gray-500">当前角色没有维护经营参数的权限。</div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <div className="flex items-center gap-3">
          <Link
            href="/settings"
            className="inline-flex items-center gap-2 rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 transition hover:bg-gray-50"
          >
            <ArrowLeft size={16} />
            返回设置
          </Link>
          <h1 className="text-sm font-semibold text-gray-900">经营参数</h1>
        </div>
        <button
          onClick={() => void handleSave()}
          disabled={isLoading || updateMutation.isPending}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700 disabled:opacity-60"
        >
          {updateMutation.isPending ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
          保存设置
        </button>
      </header>

      <div className="flex-1 overflow-auto px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
        <section className="max-w-5xl rounded-2xl border border-gray-100 bg-white p-6">
          <div className="flex items-start gap-4">
            <div className="rounded-2xl bg-blue-50 p-3 text-blue-600">
              <SlidersHorizontal size={20} />
            </div>
            <div>
              <h2 className="text-base font-semibold text-gray-900">统一参数入口</h2>
              <p className="mt-1 text-sm text-gray-500">
                这里维护的付款方式、收支分类会直接出现在经营收支页面；库存预警值会成为新建车型的默认阈值。
              </p>
            </div>
          </div>

          {isLoading ? (
            <div className="py-16 text-center text-gray-400">
              <Loader2 size={20} className="mx-auto animate-spin" />
            </div>
          ) : (
            <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
              <div className="grid gap-5">
                <Field label="默认库存预警值" helper="新建车型时，如果没有单独设置库存预警值，就使用这里的默认值。">
                  <input
                    type="number"
                    min="0"
                    value={defaultStockWarning}
                    onChange={(e) => setDefaultStockWarning(e.target.value)}
                    className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                  />
                </Field>

                <Field label="收入分类" helper="每行一个分类，例如：零售收款、批发收款、其他收入。">
                  <textarea
                    rows={6}
                    value={incomeCategories}
                    onChange={(e) => setIncomeCategories(e.target.value)}
                    className="w-full rounded-2xl border border-gray-200 px-3 py-3 text-sm"
                  />
                </Field>

                <Field label="支出分类" helper="每行一个分类，例如：进货付款、运费、售后费用。">
                  <textarea
                    rows={6}
                    value={expenseCategories}
                    onChange={(e) => setExpenseCategories(e.target.value)}
                    className="w-full rounded-2xl border border-gray-200 px-3 py-3 text-sm"
                  />
                </Field>

                <Field label="支付方式" helper="每行一个支付方式，付款登记和经营收支弹窗会直接读取这里。">
                  <textarea
                    rows={6}
                    value={paymentMethods}
                    onChange={(e) => setPaymentMethods(e.target.value)}
                    className="w-full rounded-2xl border border-gray-200 px-3 py-3 text-sm"
                  />
                </Field>
              </div>

              <aside className="rounded-2xl border border-gray-100 bg-gray-50/80 p-5">
                <div className="text-sm font-semibold text-gray-900">生效预览</div>
                <PreviewList title="新车型默认预警值" items={[`${Number(defaultStockWarning || 0)} 台`]} />
                <PreviewList title="收入分类" items={preview.income} />
                <PreviewList title="支出分类" items={preview.expense} />
                <PreviewList title="支付方式" items={preview.payment} />
              </aside>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function Field({
  label,
  helper,
  children,
}: {
  label: string;
  helper: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-col gap-2">
      <div>
        <div className="text-sm font-medium text-gray-900">{label}</div>
        <div className="mt-1 text-xs text-gray-500">{helper}</div>
      </div>
      {children}
    </label>
  );
}

function PreviewList({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="mt-5">
      <div className="text-xs font-medium uppercase tracking-[0.14em] text-gray-500">{title}</div>
      <div className="mt-3 flex flex-wrap gap-2">
        {items.length > 0 ? (
          items.map((item) => (
            <span
              key={`${title}-${item}`}
              className="rounded-full border border-gray-200 bg-white px-3 py-1 text-xs text-gray-700"
            >
              {item}
            </span>
          ))
        ) : (
          <span className="text-xs text-gray-400">暂无配置</span>
        )}
      </div>
    </div>
  );
}
