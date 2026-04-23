"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type ReactNode } from "react";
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
      <div
        className="flex h-full items-center justify-center px-8"
        style={{ backgroundColor: "var(--color-canvas)" }}
      >
        <div
          className="card-editorial px-10 py-12 text-center max-w-md"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="mx-auto mb-4 flex h-10 w-10 items-center justify-center"
            style={{
              borderRadius: "var(--radius-md)",
              backgroundColor: "var(--color-warning-wash)",
              color: "var(--color-warning)",
            }}
          >
            <SlidersHorizontal size={18} />
          </div>
          <p className="label-caps mb-2">Access · 权限</p>
          <h2 className="font-display text-[22px] tracking-tight" style={{ color: "var(--color-ink)" }}>
            无权限访问经营参数
          </h2>
          <p className="mt-2 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            当前角色没有维护经营参数的权限。
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header */}
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <Link
            href="/settings"
            className="inline-flex items-center gap-1.5 text-[12px] mb-3 transition-colors"
            style={{ color: "var(--color-ink-muted)" }}
          >
            <ArrowLeft size={12} />
            <span className="label-caps m-0">返回设置</span>
          </Link>
          <p className="label-caps mb-2.5">Admin · 经营参数</p>
          <h1 className="text-4xl tracking-tight">业务基础设置</h1>
          <p className="mt-2 max-w-xl text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            维护在收支、库存模块中统一使用的基础字典：库存预警、收支分类与支付方式。
          </p>
        </div>
        <button
          onClick={() => void handleSave()}
          disabled={isLoading || updateMutation.isPending}
          className="btn-ink disabled:opacity-60"
        >
          {updateMutation.isPending ? (
            <Loader2 size={14} className="animate-spin" />
          ) : (
            <Save size={14} />
          )}
          保存设置
          <span className="kbd ml-1">⌘S</span>
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <section className="max-w-6xl">
          {isLoading ? (
            <div className="card-flat py-20 text-center">
              <Loader2
                size={20}
                className="mx-auto animate-spin"
                style={{ color: "var(--color-ink-subtle)" }}
              />
            </div>
          ) : (
            <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
              {/* Main form panel */}
              <div className="space-y-5">
                <Panel
                  eyebrow="Inventory · 库存"
                  title="默认库存预警值"
                  description="新建车型时，如果未单独设置预警阈值，将使用该默认值。"
                >
                  <div className="flex items-end gap-3">
                    <input
                      type="number"
                      min="0"
                      value={defaultStockWarning}
                      onChange={(e) => setDefaultStockWarning(e.target.value)}
                      className="input-ink w-40 font-mono"
                    />
                    <span className="text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                      台
                    </span>
                  </div>
                </Panel>

                <Panel
                  eyebrow="Income · 收入分类"
                  title="收入分类字典"
                  description="每行一个分类，会直接出现在经营收支新增窗口里。"
                >
                  <textarea
                    rows={6}
                    value={incomeCategories}
                    onChange={(e) => setIncomeCategories(e.target.value)}
                    className="input-ink w-full py-2.5 font-mono text-[13px]"
                    placeholder="零售收款&#10;批发收款&#10;其他收入"
                  />
                </Panel>

                <Panel
                  eyebrow="Expense · 支出分类"
                  title="支出分类字典"
                  description="每行一个分类，例如：进货付款、运费、售后费用。"
                >
                  <textarea
                    rows={6}
                    value={expenseCategories}
                    onChange={(e) => setExpenseCategories(e.target.value)}
                    className="input-ink w-full py-2.5 font-mono text-[13px]"
                    placeholder="进货付款&#10;运费&#10;售后费用"
                  />
                </Panel>

                <Panel
                  eyebrow="Payment · 支付方式"
                  title="支付方式字典"
                  description="付款登记和经营收支弹窗会直接读取这里。"
                >
                  <textarea
                    rows={6}
                    value={paymentMethods}
                    onChange={(e) => setPaymentMethods(e.target.value)}
                    className="input-ink w-full py-2.5 font-mono text-[13px]"
                    placeholder="现金&#10;对公转账&#10;微信&#10;支付宝"
                  />
                </Panel>
              </div>

              {/* Sticky preview aside */}
              <aside className="relative">
                <div className="sticky top-6 space-y-5">
                  <div
                    className="card-flat p-5"
                    style={{
                      background:
                        "linear-gradient(180deg, var(--color-accent-wash) 0%, var(--color-surface) 90%)",
                    }}
                  >
                    <p className="label-caps mb-1">Preview · 生效预览</p>
                    <p className="text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                      下方列表实时反映保存后在业务端生效的字典内容。
                    </p>
                  </div>

                  <div className="card-flat p-5">
                    <PreviewList title="新车型默认预警值" items={[`${Number(defaultStockWarning || 0)} 台`]} tone="warning" />
                    <PreviewList title="收入分类" items={preview.income} tone="success" />
                    <PreviewList title="支出分类" items={preview.expense} tone="danger" />
                    <PreviewList title="支付方式" items={preview.payment} tone="accent" />
                  </div>
                </div>
              </aside>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function Panel({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow: string;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section className="card-flat p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="label-caps mb-1">{eyebrow}</p>
          <h3 className="text-[16px] font-medium tracking-tight" style={{ color: "var(--color-ink)" }}>
            {title}
          </h3>
          <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
            {description}
          </p>
        </div>
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function PreviewList({
  title,
  items,
  tone = "neutral",
}: {
  title: string;
  items: string[];
  tone?: "success" | "danger" | "accent" | "warning" | "neutral";
}) {
  const pillClass: Record<string, string> = {
    success: "pill pill-success",
    danger: "pill pill-danger",
    accent: "pill pill-accent",
    warning: "pill pill-warning",
    neutral: "pill",
  };
  return (
    <div className="mt-5 first:mt-0">
      <div className="flex items-center justify-between">
        <span className="label-caps">{title}</span>
        <span
          className="text-[10px] font-mono"
          style={{ color: "var(--color-ink-faint)" }}
        >
          {items.length}
        </span>
      </div>
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {items.length > 0 ? (
          items.map((item) => (
            <span key={`${title}-${item}`} className={pillClass[tone]}>
              {item}
            </span>
          ))
        ) : (
          <span className="text-[12px]" style={{ color: "var(--color-ink-faint)" }}>
            暂无配置
          </span>
        )}
      </div>
    </div>
  );
}
