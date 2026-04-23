"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, Sparkles } from "lucide-react";
import { REGISTER_PATH } from "@/shared/auth";

type BillingMode = "monthly" | "yearly";

const plans = [
  {
    id: "basic",
    name: "基础版",
    english: "Starter",
    description: "适合新店主和夫妻店，先把经营账、库存账跑顺。",
    monthlyPrice: 69,
    yearlyPrice: 690,
    highlight: false,
    badge: null,
    features: [
      "全车、配件库存与预警",
      "采购、销售、换购单据流转",
      "基础财务收支与经营流水",
      "老板随时看库存和利润大盘",
    ],
  },
  {
    id: "pro",
    name: "专业版",
    english: "Professional",
    description: "适合门店稳定增长阶段，需要把流程跑细、账目跑清。",
    monthlyPrice: 199,
    yearlyPrice: 1990,
    highlight: true,
    badge: "推荐",
    features: [
      "包含基础版全部能力",
      "BOM、配件与多品牌进销存",
      "经营分析看板与多角色协同",
      "批发分销订货与对账支持",
    ],
  },
  {
    id: "chain",
    name: "连锁版",
    english: "Chain",
    description: "适合多门店与区域经营团队，统一看盘和统一管控。",
    monthlyPrice: 399,
    yearlyPrice: 3990,
    highlight: false,
    badge: "多门店",
    features: [
      "包含专业版全部能力",
      "多门店、多仓统一经营视图",
      "跨店调拨与门店经营对比",
      "角色权限、组织架构与审批扩展",
    ],
  },
];

function buildRegisterHref(plan: string, billing: BillingMode, trial = false) {
  const params = new URLSearchParams({
    next: "/dashboard",
    plan,
    billing,
  });
  if (trial) {
    params.set("mode", "trial");
  }
  return `${REGISTER_PATH}?${params.toString()}`;
}

export default function PricingPage() {
  const [billingMode, setBillingMode] = useState<BillingMode>("monthly");

  return (
    <main
      className="min-h-screen"
      style={{ backgroundColor: "var(--color-canvas)", color: "var(--color-ink)" }}
    >
      {/* Top bar ------------------------------------------------------- */}
      <header
        className="sticky top-0 z-20 backdrop-blur-md"
        style={{
          backgroundColor: "hsl(30 20% 99% / 0.85)",
          borderBottom: "1px solid var(--color-hairline)",
        }}
      >
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-6">
          <Link href="/" className="flex items-center gap-2">
            <span
              className="flex h-6 w-6 items-center justify-center rounded-sm text-[11px] font-semibold"
              style={{ backgroundColor: "var(--color-ink)", color: "hsl(0 0% 100%)" }}
            >
              C
            </span>
            <span className="font-display text-[17px] tracking-tight">ComeBike</span>
            <span className="label-caps hidden sm:inline-block">ERP</span>
          </Link>
          <div className="flex items-center gap-3">
            <Link href="/" className="btn-ghost text-[12px]">
              回首页
            </Link>
            <Link
              href={buildRegisterHref("trial", billingMode, true)}
              className="btn-outline text-[12px]"
            >
              免费试用 7 天
              <ArrowRight size={13} />
            </Link>
          </div>
        </div>
      </header>

      {/* Hero ---------------------------------------------------------- */}
      <section className="mx-auto max-w-6xl px-6 pt-20 pb-10 text-center">
        <p className="label-caps">Pricing · 订阅计划</p>
        <h1 className="mt-6 text-5xl tracking-tight sm:text-6xl">
          选择属于你门店的
          <span className="font-display-italic"> 节奏 </span>
        </h1>
        <p
          className="mx-auto mt-5 max-w-xl text-balance text-[14px] leading-relaxed"
          style={{ color: "var(--color-ink-muted)" }}
        >
          从单店入门到连锁集成，ComeBike ERP 给你一条清晰的增长路径。
          所有计划均支持 7 天免费试用，无需信用卡。
        </p>

        {/* Segmented billing toggle */}
        <div
          className="mt-10 inline-flex items-center gap-1 rounded-full p-1"
          style={{
            backgroundColor: "var(--color-surface)",
            boxShadow: "inset 0 0 0 1px var(--color-hairline)",
          }}
        >
          <SegmentButton active={billingMode === "monthly"} onClick={() => setBillingMode("monthly")}>
            月付
          </SegmentButton>
          <SegmentButton active={billingMode === "yearly"} onClick={() => setBillingMode("yearly")}>
            年付
            <span
              className="ml-1.5 rounded-full px-1.5 py-0.5 text-[10px] font-medium"
              style={{
                backgroundColor: "var(--color-accent-wash)",
                color: "var(--color-accent-pressed)",
              }}
            >
              省 2 个月
            </span>
          </SegmentButton>
        </div>
      </section>

      {/* Plans --------------------------------------------------------- */}
      <section className="mx-auto max-w-6xl px-6 pb-24">
        <div className="grid gap-6 md:grid-cols-3">
          {plans.map((plan, index) => {
            const isYearly = billingMode === "yearly";
            const price = isYearly ? plan.yearlyPrice : plan.monthlyPrice;

            return (
              <article
                key={plan.id}
                className={plan.highlight ? "card-editorial relative" : "card-flat relative"}
                style={
                  plan.highlight
                    ? {
                        boxShadow:
                          "inset 0 0 0 1px var(--color-ink), 0 12px 32px -16px rgb(0 0 0 / 0.15)",
                      }
                    : undefined
                }
              >
                {plan.highlight ? (
                  <span
                    className="absolute -top-2.5 left-6 inline-flex h-5 items-center rounded-full px-2.5 text-[10px] font-medium tracking-wider uppercase"
                    style={{
                      backgroundColor: "var(--color-ink)",
                      color: "hsl(0 0% 100%)",
                      letterSpacing: "0.08em",
                    }}
                  >
                    {plan.badge}
                  </span>
                ) : null}

                <div className="flex h-full flex-col p-7">
                  {/* Eyebrow ------------------------------------------ */}
                  <div className="flex items-center justify-between">
                    <p className="label-caps">
                      <span className="font-mono mr-2">0{index + 1}</span>
                      {plan.english}
                    </p>
                    {!plan.highlight && plan.badge ? (
                      <span className="pill">{plan.badge}</span>
                    ) : null}
                  </div>

                  <h2 className="mt-4 font-display text-3xl tracking-tight">{plan.name}</h2>
                  <p className="mt-2 text-[13px] leading-relaxed" style={{ color: "var(--color-ink-muted)" }}>
                    {plan.description}
                  </p>

                  {/* Price -------------------------------------------- */}
                  <div className="mt-7 flex items-baseline gap-1.5">
                    <span className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                      ¥
                    </span>
                    <span className="font-display text-5xl tracking-tight tabular-nums">
                      {price}
                    </span>
                    <span className="text-[13px]" style={{ color: "var(--color-ink-subtle)" }}>
                      / {isYearly ? "年" : "月"}
                    </span>
                  </div>
                  <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-subtle)" }}>
                    {isYearly ? "按年结算 · 平均每月省 ¥" + Math.round(((plan.monthlyPrice * 12) - plan.yearlyPrice) / 12) : "按月灵活开通 · 随时升级"}
                  </p>

                  {/* CTA ---------------------------------------------- */}
                  <Link
                    href={buildRegisterHref(plan.id, billingMode)}
                    className={plan.highlight ? "btn-ink mt-6 w-full" : "btn-outline mt-6 w-full"}
                  >
                    选择并继续
                    <ArrowRight size={13} />
                  </Link>

                  <div className="my-6 divider-hair" />

                  {/* Features ----------------------------------------- */}
                  <div className="mb-3 flex items-center gap-1.5">
                    <Sparkles size={12} style={{ color: "var(--color-accent)" }} />
                    <span className="label-caps">核心能力</span>
                  </div>
                  <ul className="flex-1 space-y-3">
                    {plan.features.map((feature) => (
                      <li key={feature} className="flex items-start gap-2.5 text-[13px] leading-relaxed">
                        <Check
                          size={14}
                          className="mt-0.5 shrink-0"
                          style={{ color: plan.highlight ? "var(--color-accent)" : "var(--color-ink)" }}
                        />
                        <span style={{ color: "var(--color-ink)" }}>{feature}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </article>
            );
          })}
        </div>

        {/* Footer ornaments -------------------------------------------- */}
        <div className="mt-16 flex flex-col items-center gap-3">
          <div className="rule-dotted w-16" />
          <p className="text-[12px]" style={{ color: "var(--color-ink-subtle)" }}>
            所有计划均包含免费迁移协助 · 随时可以升级或降级 · 按实际天数退款
          </p>
        </div>
      </section>
    </main>
  );
}

function SegmentButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center rounded-full px-5 py-2 text-[13px] font-medium transition-all duration-200"
      style={{
        backgroundColor: active ? "var(--color-ink)" : "transparent",
        color: active ? "hsl(0 0% 100%)" : "var(--color-ink-muted)",
      }}
    >
      {children}
    </button>
  );
}
