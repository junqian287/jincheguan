"use client";

import { useState } from "react";
import { ArrowRight, Check, Sparkles } from "lucide-react";
import { REGISTER_PATH } from "@/lib/auth/constants";

type BillingMode = "monthly" | "yearly";

const plans = [
  {
    id: "basic",
    name: "基础版",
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
    <div className="min-h-screen bg-[#f2f3f0] px-5 py-8 text-neutral-950 md:px-8 md:py-10">
      <div className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-7xl flex-col rounded-[32px] bg-[radial-gradient(circle_at_top,_rgba(255,255,255,0.92),_rgba(242,243,240,0.84)_60%,_rgba(232,234,229,0.95))] px-5 py-8 shadow-[0_30px_80px_rgba(15,23,42,0.08)] ring-1 ring-black/5 md:px-10 md:py-12">
        <div className="flex justify-end">
          <a
            href={buildRegisterHref("trial", billingMode, true)}
            className="inline-flex items-center gap-2 rounded-full border border-amber-200 bg-white/85 px-4 py-2 text-sm font-medium text-amber-900 shadow-sm transition hover:bg-white"
          >
            免费试用 7 天
            <ArrowRight size={16} />
          </a>
        </div>

        <div className="mt-8 flex flex-col items-center text-center">
          <h1 className="text-3xl font-semibold tracking-tight text-neutral-900 md:text-5xl">
            选择你的订阅方式
          </h1>
          <div className="mt-5 inline-flex rounded-full border border-[#cbccc9] bg-[#e7e8e5] p-1">
            <button
              type="button"
              onClick={() => setBillingMode("monthly")}
              className={`rounded-full px-5 py-2 text-sm font-medium transition ${
                billingMode === "monthly"
                  ? "bg-neutral-950 text-white shadow-[0_8px_18px_rgba(15,23,42,0.18)]"
                  : "text-neutral-500"
              }`}
            >
              月付
            </button>
            <button
              type="button"
              onClick={() => setBillingMode("yearly")}
              className={`rounded-full px-5 py-2 text-sm font-medium transition ${
                billingMode === "yearly" ? "bg-white text-neutral-900" : "text-neutral-500"
              }`}
            >
              年付
            </button>
          </div>
        </div>

        <div className="mt-10 grid gap-6 lg:grid-cols-3 lg:gap-8">
          {plans.map((plan) => {
            const isYearly = billingMode === "yearly";
            const price = isYearly ? plan.yearlyPrice : plan.monthlyPrice;

            return (
              <article
                key={plan.id}
                className={`flex h-full flex-col rounded-[24px] border bg-white shadow-[0_18px_50px_rgba(15,23,42,0.08)] ${
                  plan.highlight ? "border-[#ff8400] shadow-[0_22px_60px_rgba(255,132,0,0.16)]" : "border-[#cbccc9]"
                }`}
              >
                <div className="flex min-h-[240px] flex-col gap-6 p-6">
                  <div className="flex min-h-[108px] items-start justify-between gap-4">
                    <div className="flex-1">
                      <h2 className="text-2xl font-semibold text-neutral-900">{plan.name}</h2>
                      <p className="mt-2 text-sm leading-6 text-neutral-500">{plan.description}</p>
                    </div>
                    <div className="flex min-h-7 min-w-[60px] justify-end">
                      {plan.badge ? (
                        <div
                          className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold ${
                            plan.highlight ? "bg-[#fff1e3] text-[#d96a00]" : "bg-neutral-100 text-neutral-500"
                          }`}
                        >
                          {plan.badge}
                        </div>
                      ) : null}
                    </div>
                  </div>

                  <div className="flex min-h-[74px] flex-col justify-end">
                    <div className="text-4xl font-semibold tracking-tight text-neutral-950">
                      ¥{price}
                      <span className="ml-2 text-xl text-neutral-500">/ {isYearly ? "年" : "月"}</span>
                    </div>
                    <p className="mt-2 text-sm text-neutral-500">
                      {isYearly ? "按年结算，适合长期稳定经营。" : "按月灵活开通，适合先跑流程。"}
                    </p>
                  </div>
                </div>

                <div className="px-6">
                  <button
                    type="button"
                    className="inline-flex h-11 w-full items-center justify-center rounded-xl bg-neutral-100 text-sm font-medium text-neutral-900 transition hover:bg-neutral-200"
                  >
                    选择并继续
                  </button>
                </div>

                <div className="mt-6 flex flex-1 flex-col border-t border-dashed border-neutral-200 px-6 py-6">
                  <div className="mb-4 flex min-h-7 items-center">
                    <div className="inline-flex items-center gap-2 rounded-full bg-neutral-100 px-3 py-1 text-xs font-medium text-neutral-600">
                      <Sparkles size={14} />
                      包含以下核心能力
                    </div>
                  </div>
                  <ul className="space-y-3">
                    {plan.features.map((feature) => (
                      <li key={feature} className="flex items-start gap-3 text-sm leading-6 text-neutral-700">
                        <span className="mt-1 inline-flex h-5 w-5 items-center justify-center rounded-full bg-neutral-900 text-white">
                          <Check size={12} />
                        </span>
                        <span>{feature}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </div>
  );
}
