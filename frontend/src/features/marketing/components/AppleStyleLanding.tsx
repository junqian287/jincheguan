"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { ArrowUpRight, Layers, BarChart3, Wallet, ShieldCheck, Check, TrendingUp, Boxes, AlertTriangle, Route } from "lucide-react";
import { LOGIN_PATH, PRICING_PATH, REGISTER_PATH } from "@/shared/auth";

const EASE_PREMIUM = "cubic-bezier(0.16, 1, 0.3, 1)";

function buildRegisterHref(plan: string, trial = false) {
  const params = new URLSearchParams({ next: "/dashboard", plan, billing: "monthly" });
  if (trial) params.set("mode", "trial");
  return `${REGISTER_PATH}?${params.toString()}`;
}

/* ========================================================================
   1. 社会认同标签
   ======================================================================== */
function SocialProofBadge() {
  return (
    <div
      className="-translate-y-4 mb-8 inline-flex items-center gap-2.5 rounded-full border border-white/50 bg-white/[0.72] px-4 py-2 text-[14px] font-semibold tracking-[-0.02em] text-black/[0.68] backdrop-blur-[18px] shadow-[0_8px_24px_rgba(0,0,0,0.06)] transition-all duration-300 hover:-translate-y-0.5 hover:border-black/[0.08] hover:shadow-[0_12px_30px_rgba(0,0,0,0.06)]"
      style={{
        animation: "floating 6s ease-in-out infinite",
      }}
    >
      <span
        className="h-2 w-2 rounded-full"
        style={{
          background: "linear-gradient(135deg, #00C896, #34D399)",
          boxShadow: "0 0 12px rgba(0, 200, 150, 0.22)",
          animation: "pulse-dot-breathe 2.8s ease-in-out infinite",
        }}
      />
      <span>实时库存 · 销售 · 财务同步</span>
    </div>
  );
}

/* ========================================================================
   2. 嵌套式主按钮 (Vercel / OpenAI 风格)
   ======================================================================== */
function NestedCtaButton({
  href,
  label,
  variant = "dark",
}: {
  href: string;
  label: string;
  variant?: "dark" | "light";
}) {
  const isDark = variant === "dark";
  return (
    <Link
      href={href}
      className="group inline-flex h-12 items-center gap-3 rounded-full pl-7 pr-1.5 text-[14px] font-medium transition-all duration-500 hover:-translate-y-1"
      style={{
        backgroundColor: isDark ? "#111111" : "#ffffff",
        color: isDark ? "#ffffff" : "#111111",
        transitionTimingFunction: EASE_PREMIUM,
        boxShadow: isDark
          ? "0 20px 50px -12px rgba(0,0,0,0.35)"
          : "0 0 40px rgba(255,255,255,0.1)",
      }}
    >
      <span>{label}</span>
      <span
        className="flex h-9 w-9 items-center justify-center rounded-full transition-transform duration-500"
        style={{
          backgroundColor: isDark ? "#ffffff" : "#111111",
          color: isDark ? "#111111" : "#ffffff",
          transitionTimingFunction: EASE_PREMIUM,
        }}
      >
        <ArrowUpRight
          size={16}
          className="transition-transform duration-300 group-hover:scale-110"
          strokeWidth={2.5}
        />
      </span>
    </Link>
  );
}

/* ========================================================================
   3. Hero 底部悬浮微型 UI 卡片
   ======================================================================== */
function FloatingMicroCards() {
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-[12%] hidden lg:block">
      {/* 左侧：收入趋势卡片 */}
      <div
        className="absolute left-[8%] top-0 rounded-xl border border-neutral-200/60 bg-white/90 px-4 py-3 shadow-[0_8px_30px_-8px_rgba(0,0,0,0.08)] backdrop-blur-sm"
        style={{ animation: "float 6s ease-in-out infinite" }}
      >
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
            <TrendingUp size={14} strokeWidth={2.5} />
          </div>
          <div>
            <p className="text-[10px] font-medium text-neutral-400">本月净额</p>
            <p className="text-[13px] font-semibold text-[#111111]">¥ 128,450</p>
          </div>
        </div>
        <div className="mt-2 flex items-center gap-1">
          <div className="h-1 w-6 rounded-full bg-emerald-400" />
          <div className="h-1 w-8 rounded-full bg-emerald-300" />
          <div className="h-1 w-5 rounded-full bg-emerald-500" />
          <div className="h-1 w-7 rounded-full bg-emerald-200" />
          <span className="ml-1 text-[9px] font-medium text-emerald-600">+12%</span>
        </div>
      </div>

      {/* 右侧：库存确认卡片 */}
      <div
        className="absolute right-[10%] top-4 rounded-xl border border-neutral-200/60 bg-white/90 px-4 py-3 shadow-[0_8px_30px_-8px_rgba(0,0,0,0.08)] backdrop-blur-sm"
        style={{ animation: "float-delayed 7s ease-in-out infinite" }}
      >
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-neutral-100 text-[#111111]">
            <Boxes size={14} strokeWidth={2} />
          </div>
          <div>
            <p className="text-[10px] font-medium text-neutral-400">库存状态</p>
            <p className="text-[13px] font-semibold text-[#111111]">1,268 台在库</p>
          </div>
        </div>
        <div className="mt-2 flex items-center gap-1.5">
          <span className="flex h-3.5 w-3.5 items-center justify-center rounded-full bg-emerald-100 text-emerald-600">
            <Check size={8} strokeWidth={3} />
          </span>
          <span className="text-[10px] text-neutral-500">低库存 18 · 缺货 6</span>
        </div>
      </div>

      {/* 中间偏右：单据状态卡片 */}
      <div
        className="absolute right-[28%] -top-8 rounded-xl border border-neutral-200/60 bg-white/90 px-3.5 py-2.5 shadow-[0_8px_30px_-8px_rgba(0,0,0,0.08)] backdrop-blur-sm"
        style={{ animation: "float-slow 5s ease-in-out infinite" }}
      >
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-amber-400" />
          <span className="text-[11px] font-medium text-[#111111]">42 笔待处理</span>
        </div>
        <p className="mt-0.5 text-[9px] text-neutral-400">采购、入库、退换货</p>
      </div>
    </div>
  );
}

/* ========================================================================
   4. 模块引导标签
   ======================================================================== */
function SectionEyebrow({ icon, label }: { icon: React.ReactNode; label: string }) {
  return (
    <div className="mb-5 inline-flex items-center gap-2.5 rounded-full border border-neutral-200/80 bg-gradient-to-r from-white to-neutral-50/80 px-4 py-2 text-[13px] font-semibold text-neutral-600 shadow-sm backdrop-blur-sm">
      <span className="flex h-5 w-5 items-center justify-center rounded-md bg-neutral-100 text-neutral-500">
        {icon}
      </span>
      <span>{label}</span>
    </div>
  );
}

/* ========================================================================
   NAVIGATION
   ======================================================================== */
function HeroNav() {
  return (
    <header className="fixed inset-x-0 top-0 z-50 border-b border-neutral-200/60 bg-white/80 backdrop-blur-xl">
      <nav className="mx-auto flex h-16 max-w-[1440px] items-center justify-between px-6 sm:px-10 lg:px-16">
        <Link href="/" className="flex items-center gap-3" aria-label="回到 ComeBike 首页">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#111111]">
            <span className="text-xs font-bold text-white">CB</span>
          </div>
          <span className="text-[17px] font-semibold tracking-tight text-[#111111]">ComeBike</span>
        </Link>
        <div className="hidden items-center gap-8 md:flex">
          <a href="#features" className="text-[13px] font-medium text-neutral-500 transition-colors duration-300 hover:text-[#111111]">
            核心模块
          </a>
          <a href="#workflow" className="text-[13px] font-medium text-neutral-500 transition-colors duration-300 hover:text-[#111111]">
            业务流转
          </a>
          <Link href={PRICING_PATH} className="text-[13px] font-medium text-neutral-500 transition-colors duration-300 hover:text-[#111111]">
            订阅方案
          </Link>
          <Link
            href={LOGIN_PATH}
            className="inline-flex h-9 items-center justify-center rounded-full bg-[#111111] px-5 text-[13px] font-medium text-white transition-all duration-300 hover:-translate-y-0.5 hover:shadow-lg hover:shadow-black/15"
          >
            登录
          </Link>
        </div>
        <div className="md:hidden">
          <Link
            href={LOGIN_PATH}
            className="inline-flex h-9 items-center justify-center rounded-full bg-[#111111] px-5 text-[13px] font-medium text-white"
          >
            登录
          </Link>
        </div>
      </nav>
    </header>
  );
}

/* ========================================================================
   HERO SECTION
   ======================================================================== */
function HeroSection() {
  return (
    <section className="relative flex h-screen flex-col items-center justify-center overflow-hidden bg-white px-6">
      {/* 极淡灰色网格纹理 */}
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.35]"
        style={{
          backgroundImage:
            "linear-gradient(to right, #f0f0f0 1px, transparent 1px), linear-gradient(to bottom, #f0f0f0 1px, transparent 1px)",
          backgroundSize: "64px 64px",
        }}
      />

      {/* 中心品牌色光晕 — 把所有元素聚在一起 */}
      <div
        className="pointer-events-none absolute left-1/2 top-1/2 h-[900px] w-[900px] -translate-x-1/2 -translate-y-1/2 rounded-full"
        style={{
          background: "radial-gradient(circle, rgba(0,200,150,0.05) 0%, rgba(245,245,245,0.2) 45%, transparent 70%)",
          filter: "blur(80px)",
        }}
      />

      {/* ═══════════════════════════════════════════════════════════════
         巨物拼贴层：超大车辆 + 边缘裁切 + 卡片压在车身上
         ═══════════════════════════════════════════════════════════════ */}
      <div className="pointer-events-none absolute inset-0 hidden lg:block">
        {/* ── 左侧载货车：巨物感，边缘裁切，mix-blend 去白底 ── */}
        <div
          className="pointer-events-auto absolute -left-8 top-[22%] z-0 group"
          style={{
            animation: "float-bike-left 6s ease-in-out infinite",
            mixBlendMode: "multiply",
          }}
        >
          <Image
            src="/hero/ebike-cargo.png"
            alt="载货车"
            width={600}
            height={600}
            className="w-[400px] object-contain opacity-40 transition-opacity duration-700 group-hover:opacity-100 xl:w-[480px]"
            priority
          />
        </div>

        {/* ── 右侧休闲三轮车：巨物感，边缘裁切，mix-blend 去白底 ── */}
        <div
          className="pointer-events-auto absolute -right-12 top-[38%] z-0 group"
          style={{
            animation: "float-bike-right 8s ease-in-out infinite 0.8s",
            mixBlendMode: "multiply",
          }}
        >
          <Image
            src="/hero/ebike-trike-leisure.png"
            alt="休闲三轮车"
            width={500}
            height={400}
            className="w-[360px] object-contain opacity-40 transition-opacity duration-700 group-hover:opacity-100 xl:w-[420px]"
            priority
          />
        </div>

        {/* ── UI 微卡片 1：本月净额（三轮车左上方空白处）── */}
        <div
          className="absolute left-[2%] top-[16%] z-10 rotate-[-3deg]"
          style={{ animation: "float 5s ease-in-out infinite" }}
        >
          {/* 虚线锚点 → 三轮车 */}
          <div
            className="absolute -left-5 top-[85%] w-6 border-t border-dashed border-neutral-200/30"
            style={{ transform: "rotate(-60deg)", transformOrigin: "right center" }}
          />
          <span className="absolute -left-1.5 top-[85%] h-1.5 w-1.5 -translate-y-1/2 rounded-full border border-neutral-200 bg-white shadow-sm" />
          <div className="rounded-xl border border-slate-100 bg-white p-3 shadow-[0_20px_40px_rgba(0,0,0,0.06)]">
            <div className="flex items-center gap-2">
              <TrendingUp size={14} strokeWidth={2} className="text-emerald-500" />
              <span className="text-[11px] font-mono text-neutral-700">本月净额 ¥128,450</span>
            </div>
            <div className="mt-1.5 flex items-center gap-1">
              <div className="h-1 w-4 rounded-full bg-emerald-400" />
              <div className="h-1 w-5 rounded-full bg-emerald-300" />
              <div className="h-1 w-3 rounded-full bg-emerald-500" />
              <span className="ml-1 text-[9px] font-medium text-emerald-600">+12%</span>
            </div>
          </div>
        </div>

        {/* ── UI 微卡片 2：库存总量（休闲三轮车右上方空白处）── */}
        <div
          className="absolute right-[2%] top-[26%] z-10 rotate-[5deg]"
          style={{ animation: "float-delayed 6s ease-in-out infinite 0.3s" }}
        >
          {/* 虚线锚点 → 休闲三轮车 */}
          <div
            className="absolute -right-5 top-[25%] w-6 border-t border-dashed border-neutral-200/30"
            style={{ transform: "rotate(55deg)", transformOrigin: "left center" }}
          />
          <span className="absolute -right-1.5 top-[25%] h-1.5 w-1.5 -translate-y-1/2 rounded-full border border-neutral-200 bg-white shadow-sm" />
          <div className="rounded-xl border border-slate-100 bg-white p-3 shadow-[0_20px_40px_rgba(0,0,0,0.06)]">
            <div className="flex items-center gap-2">
              <Boxes size={14} strokeWidth={2} className="text-neutral-500" />
              <span className="text-[11px] font-mono text-neutral-700">库存: 1,268台</span>
            </div>
            <div className="mt-1.5 flex items-center gap-1.5">
              <span className="flex h-3 w-3 items-center justify-center rounded-full bg-emerald-100 text-emerald-600">
                <Check size={8} strokeWidth={3} />
              </span>
              <span className="text-[10px] text-neutral-500">低库存 18 · 缺货 6</span>
            </div>
          </div>
        </div>

        {/* ── UI 微卡片 3：待回款（休闲三轮车右下方空白处）── */}
        <div
          className="absolute right-[2%] top-[70%] z-10 rotate-[-4deg]"
          style={{ animation: "float-slow 5.5s ease-in-out infinite 0.6s" }}
        >
          {/* 虚线锚点 → 休闲三轮车 */}
          <div
            className="absolute -right-5 top-[15%] w-6 border-t border-dashed border-neutral-200/30"
            style={{ transform: "rotate(-40deg)", transformOrigin: "left center" }}
          />
          <span className="absolute -right-1.5 top-[15%] h-1.5 w-1.5 -translate-y-1/2 rounded-full border border-neutral-200 bg-white shadow-sm" />
          <div className="rounded-xl border border-slate-100 bg-white p-3 shadow-[0_20px_40px_rgba(0,0,0,0.06)]">
            <div className="flex items-center gap-2">
              <Wallet size={14} strokeWidth={2} className="text-neutral-500" />
              <span className="text-[11px] font-mono text-neutral-700">待回款 ¥46.2k</span>
            </div>
            <div className="mt-1">
              <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[9px] text-amber-600">3笔未结清</span>
            </div>
          </div>
        </div>

        {/* ── UI 微卡片 4：库存预警（三轮车左下方空白处）── */}
        <div
          className="absolute left-[2%] top-[50%] z-10 rotate-[2deg]"
          style={{ animation: "float 4.5s ease-in-out infinite 0.9s" }}
        >
          {/* 虚线锚点 → 三轮车 */}
          <div
            className="absolute -left-5 top-[25%] w-6 border-t border-dashed border-neutral-200/30"
            style={{ transform: "rotate(-50deg)", transformOrigin: "right center" }}
          />
          <span className="absolute -left-1.5 top-[25%] h-1.5 w-1.5 -translate-y-1/2 rounded-full border border-neutral-200 bg-white shadow-sm" />
          <div className="rounded-xl border border-slate-100 bg-white p-3 shadow-[0_20px_40px_rgba(0,0,0,0.06)]">
            <div className="flex items-center gap-2">
              <AlertTriangle size={14} strokeWidth={2} className="text-amber-500" />
              <span className="text-[11px] font-mono text-neutral-700">库存预警 6款</span>
            </div>
          </div>
        </div>
      </div>

      {/* ═══════════════════════════════════════════════════════════════
         主内容（z-10，在最上层）
         ═══════════════════════════════════════════════════════════════ */}
      <div className="relative z-10 mx-auto flex w-full max-w-[860px] flex-col items-center text-center">
        {/* 社会认同 */}
        <SocialProofBadge />

        <div className="flex flex-col items-center -translate-y-6">
          <h1 className="mx-auto max-w-[860px] pb-9 text-[44px] font-black leading-[0.95] tracking-tighter text-[#111111] sm:text-[64px] lg:text-[80px]">
            管理电动车门店，
            <br />
            <span className="font-semibold opacity-[0.42]" style={{ fontSize: '0.9em' }}>理应如此简单。</span>
          </h1>

          <Link
            href={buildRegisterHref("trial", true)}
            className="group mt-14 inline-flex items-center gap-2.5 rounded-full bg-[#111111] px-8 py-3.5 text-[14px] font-medium text-white transition-all duration-500 hover:-translate-y-0.5"
            style={{ transitionTimingFunction: EASE_PREMIUM }}
          >
            <span>开始免费试用</span>
            <span className="transition-transform duration-300 group-hover:translate-x-0.5">→</span>
          </Link>
        </div>
      </div>

      {/* 底部向下引导器 */}
      <div
        className="absolute bottom-8 left-1/2 z-10 -translate-x-1/2"
        style={{ animation: "float-down 2s ease-in-out infinite" }}
      >
        <div className="flex flex-col items-center">
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="text-slate-400"
          >
            <path d="M12 5v14M5 12l7 7 7-7" />
          </svg>
        </div>
      </div>
    </section>
  );
}

/* ========================================================================
   MARQUEE — 痛点胶囊无限滚动
   ======================================================================== */
const painPoints = [
  { text: "每天盘点到半夜", bg: "bg-red-50", textColor: "text-red-700", border: "border-red-100" },
  { text: "手工记账总出错", bg: "bg-amber-50", textColor: "text-amber-700", border: "border-amber-100" },
  { text: "库存和账对不上", bg: "bg-orange-50", textColor: "text-orange-700", border: "border-orange-100" },
  { text: "车型SKU一团乱", bg: "bg-blue-50", textColor: "text-blue-700", border: "border-blue-100" },
  { text: "老客户悄悄流失", bg: "bg-purple-50", textColor: "text-purple-700", border: "border-purple-100" },
  { text: "报表总滞后", bg: "bg-rose-50", textColor: "text-rose-700", border: "border-rose-100" },
  { text: "多仓库存看不清", bg: "bg-indigo-50", textColor: "text-indigo-700", border: "border-indigo-100" },
  { text: "协作全靠微信", bg: "bg-teal-50", textColor: "text-teal-700", border: "border-teal-100" },
];

function MarqueePill({ item }: { item: (typeof painPoints)[0] }) {
  return (
    <div
      className={`inline-flex shrink-0 items-center rounded-full border px-5 py-2.5 text-[14px] font-medium ${item.bg} ${item.textColor} ${item.border} transition-all duration-300 hover:-translate-y-1 hover:shadow-md`}
      style={{ transitionTimingFunction: EASE_PREMIUM }}
    >
      {item.text}
    </div>
  );
}

function PainPointMarquee() {
  const doubled = [...painPoints, ...painPoints];

  return (
    <section className="relative overflow-hidden border-y border-neutral-100 bg-[#FAFAFA]">
      {/* 总起引导 */}
      <div className="mx-auto max-w-[1440px] px-6 pt-14 pb-6 text-center sm:px-10 lg:px-16">
        <p className="text-[15px] font-medium leading-relaxed text-neutral-500">
          如果你也经历过这些——
        </p>
      </div>

      {/* 跑马灯 */}
      <div className="relative pb-14">
        {/* 左侧渐变遮罩 */}
        <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-24 bg-gradient-to-r from-[#FAFAFA] to-transparent" />
        {/* 右侧渐变遮罩 */}
        <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-24 bg-gradient-to-l from-[#FAFAFA] to-transparent" />

        <div
          className="flex w-max gap-4"
          style={{
            animation: "marquee 40s linear infinite",
          }}
        >
          {doubled.map((item, i) => (
            <MarqueePill key={`${item.text}-${i}`} item={item} />
          ))}
        </div>
      </div>
    </section>
  );
}

/* ========================================================================
   FEATURE SHOWCASE — Sticky Scroll + Mac 外壳演示
   ======================================================================== */
const features = [
  {
    id: "inventory",
    icon: Layers,
    label: "01 商品库存一目了然",
    title: "库存精准到每一辆车。",
    points: [
      { text: "低库存自动预警，按车型独立设置阈值", implemented: true },
      { text: "单车台账追踪车架号全生命周期", implemented: true },
    ],
    image: "/hero/comebike-stock-screen.png",
  },
  {
    id: "procurement",
    icon: BarChart3,
    label: "02 采购入库自动关联",
    title: "采购一单到底。",
    points: [
      { text: "入库确认后库存自动增加并留痕", implemented: true },
      { text: "车架号批量录入，单车台账自动生成", implemented: true },
    ],
    image: "/hero/comebike-dashboard-shot.png",
  },
  {
    id: "sales",
    icon: Wallet,
    label: "03 销售出库不丢单",
    title: "卖车收钱一笔不漏。",
    points: [
      { text: "出库后库存实时扣减并记录变动轨迹", implemented: true },
      { text: "实收金额当场记录，应收实收一目了然", implemented: true },
    ],
    image: "/hero/comebike-stock-screen.png",
  },
  {
    id: "vehicle-status",
    icon: Route,
    label: "04 车辆状态全程追踪",
    title: "每辆车走到哪一步，一眼看清。",
    points: [
      { text: "按车架号追踪付款、送验、选号到交付的全流程", implemented: true },
      { text: "验车任务一键创建，检测场与预约时间自动安排", implemented: true },
    ],
    image: "/hero/comebike-stock-screen.png",
  },
  {
    id: "finance",
    icon: ShieldCheck,
    label: "05 收支流水回到单据",
    title: "每笔账都查得到根。",
    points: [
      { text: "每笔收支关联原始业务单据双向追溯", implemented: true },
      { text: "多资金账户余额自动计算更新", implemented: true },
    ],
    image: "/hero/comebike-dashboard-shot.png",
  },
];

function MacWindow({ children, title = "门店工作台" }: { children: React.ReactNode; title?: string }) {
  return (
    <div className="relative overflow-hidden rounded-[16px] border border-white/20 bg-white/70 shadow-[0_32px_80px_-24px_rgba(0,0,0,0.12)] backdrop-blur-xl">
      {/* Mac 标题栏 */}
      <div className="flex h-9 items-center gap-2 border-b border-neutral-200/60 bg-white/60 px-4">
        <div className="flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-full bg-[#ff5f57] ring-1 ring-black/5" />
          <span className="h-3 w-3 rounded-full bg-[#febc2e] ring-1 ring-black/5" />
          <span className="h-3 w-3 rounded-full bg-[#28c840] ring-1 ring-black/5" />
        </div>
        <div className="mx-auto flex h-6 w-48 items-center justify-center rounded-md bg-neutral-100/80 text-[11px] text-neutral-400">
          ComeBike — {title}
        </div>
      </div>
      <div className="relative overflow-hidden bg-neutral-50/50">{children}</div>
    </div>
  );
}

/* ========================================================================
   FEATURE DEMO — 右侧动态操作流程演示
   ======================================================================== */
function FeatureDemo({ activeIndex }: { activeIndex: number }) {
  return (
    <MacWindow title={["库存查看", "采购入库", "销售出库", "财务收支"][activeIndex]}>
      <div className="relative aspect-[16/10] w-full overflow-hidden bg-[#f8f8f8]">
        {activeIndex === 0 && <DemoInventory />}
        {activeIndex === 1 && <DemoPurchase />}
        {activeIndex === 2 && <DemoSales />}
        {activeIndex === 3 && <DemoFinance />}
      </div>
    </MacWindow>
  );
}

/* 01 库存演示 */
function DemoInventory() {
  return (
    <div className="h-full w-full p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-[11px] font-medium text-neutral-400">库存查看中心</span>
        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-600">实时</span>
      </div>
      <div className="space-y-2">
        {[
          { name: "雅迪 冠能 T5", color: "珠光白", stock: 24, status: "normal" },
          { name: "爱玛 A500", color: "石墨灰", stock: 2, status: "warning" },
          { name: "台铃 超能 S", color: "赤陶红", stock: 0, status: "danger" },
          { name: "绿源 MODA", color: "墨绿色", stock: 18, status: "normal" },
        ].map((row, i) => (
          <div
            key={row.name}
            className="flex items-center gap-3 rounded-lg bg-white px-3 py-2.5 shadow-sm"
            style={{ animation: `fade-in-up 0.5s ${i * 0.12}s both` }}
          >
            <div className="h-8 w-8 shrink-0 rounded-md bg-neutral-100" />
            <div className="min-w-0 flex-1">
              <p className="text-[12px] font-medium text-[#111111]">{row.name}</p>
              <p className="text-[10px] text-neutral-400">{row.color}</p>
            </div>
            <div className="text-right">
              <p className={`text-[13px] font-mono font-semibold tabular-nums ${row.status === "danger" ? "text-red-500" : row.status === "warning" ? "text-amber-500" : "text-[#111111]"}`}>
                {row.stock}
              </p>
            </div>
            <span
              className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                row.status === "danger"
                  ? "bg-red-50 text-red-600 animate-pulse"
                  : row.status === "warning"
                    ? "bg-amber-50 text-amber-600"
                    : "bg-emerald-50 text-emerald-600"
              }`}
            >
              {row.status === "danger" ? "缺货" : row.status === "warning" ? "低库存" : "正常"}
            </span>
          </div>
        ))}
      </div>
      {/* 单车台账浮动卡片 */}
      <div
        className="absolute bottom-3 right-3 rounded-lg border border-neutral-200 bg-white px-3 py-2 shadow-lg"
        style={{ animation: "slide-in-right 0.6s 0.5s both" }}
      >
        <p className="text-[10px] text-neutral-400">车架号追踪</p>
        <p className="mt-0.5 text-[11px] font-mono text-[#111111]">CBK-20260514-0192</p>
        <p className="text-[9px] text-emerald-600">✓ 已入库 → 在库</p>
      </div>
    </div>
  );
}

/* 02 采购入库演示 */
function DemoPurchase() {
  return (
    <div className="h-full w-full p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-[11px] font-medium text-neutral-400">采购入库单</span>
        <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-[10px] font-medium text-neutral-500">草稿</span>
      </div>
      <div className="space-y-2">
        {[
          { label: "供应商", value: "上海雅迪总代", delay: 0 },
          { label: "车型", value: "冠能 T5 / 珠光白", delay: 0.15 },
          { label: "数量", value: "12 台", delay: 0.3 },
          { label: "单价", value: "¥ 2,850", delay: 0.45 },
        ].map((field) => (
          <div
            key={field.label}
            className="flex items-center justify-between rounded-lg bg-white px-3 py-2 shadow-sm"
            style={{ animation: `fade-in-up 0.4s ${field.delay}s both` }}
          >
            <span className="text-[11px] text-neutral-400">{field.label}</span>
            <span className="text-[12px] font-medium text-[#111111]">{field.value}</span>
          </div>
        ))}
        {/* 入库按钮动画 */}
        <div className="pt-2" style={{ animation: "fade-in-up 0.5s 0.7s both" }}>
          <div className="flex items-center justify-between rounded-lg bg-[#111111] px-3 py-2.5">
            <span className="text-[12px] font-medium text-white">确认入库</span>
            <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-[#111111]">库存 +12</span>
          </div>
        </div>
      </div>
      {/* 库存变动记录浮动卡片 */}
      <div
        className="absolute bottom-3 right-3 rounded-lg border border-neutral-200 bg-white px-3 py-2 shadow-lg"
        style={{ animation: "slide-in-right 0.6s 0.9s both" }}
      >
        <p className="text-[10px] text-neutral-400">库存变动</p>
        <div className="mt-1 flex items-center gap-2">
          <span className="text-[11px] text-neutral-500">24 →</span>
          <span className="text-[13px] font-mono font-semibold text-emerald-600">36</span>
        </div>
      </div>
    </div>
  );
}

/* 03 销售出库演示 */
function DemoSales() {
  return (
    <div className="h-full w-full p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-[11px] font-medium text-neutral-400">销售出库单</span>
        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-600">已出库</span>
      </div>
      <div className="space-y-2">
        {[
          { label: "客户", value: "张三", delay: 0 },
          { label: "车型", value: "冠能 T5 / 珠光白", delay: 0.1 },
          { label: "数量", value: "1 台", delay: 0.2 },
          { label: "单价", value: "¥ 3,200", delay: 0.3 },
        ].map((field) => (
          <div
            key={field.label}
            className="flex items-center justify-between rounded-lg bg-white px-3 py-2 shadow-sm"
            style={{ animation: `fade-in-up 0.4s ${field.delay}s both` }}
          >
            <span className="text-[11px] text-neutral-400">{field.label}</span>
            <span className="text-[12px] font-medium text-[#111111]">{field.value}</span>
          </div>
        ))}
        {/* 收款记录 */}
        <div className="flex items-center justify-between rounded-lg bg-emerald-50 px-3 py-2" style={{ animation: "fade-in-up 0.5s 0.5s both" }}>
          <span className="text-[11px] text-emerald-700">实收金额</span>
          <span className="text-[14px] font-mono font-semibold text-emerald-700">¥ 3,200</span>
        </div>
      </div>
      {/* 库存扣减浮动卡片 */}
      <div
        className="absolute bottom-3 right-3 rounded-lg border border-neutral-200 bg-white px-3 py-2 shadow-lg"
        style={{ animation: "slide-in-right 0.6s 0.7s both" }}
      >
        <p className="text-[10px] text-neutral-400">库存扣减</p>
        <div className="mt-1 flex items-center gap-2">
          <span className="text-[11px] text-neutral-500">36 →</span>
          <span className="text-[13px] font-mono font-semibold text-red-500">35</span>
        </div>
      </div>
    </div>
  );
}

/* 04 财务收支演示 */
function DemoFinance() {
  return (
    <div className="h-full w-full p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-[11px] font-medium text-neutral-400">收支账本</span>
        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-600">本月</span>
      </div>
      <div className="space-y-2">
        {[
          { type: "收入", category: "整车销售", amount: "+¥ 3,200", order: "出库单 CK-0521-001", delay: 0, tone: "emerald" },
          { type: "支出", category: "采购付款", amount: "-¥ 28,500", order: "入库单 RK-0520-008", delay: 0.15, tone: "neutral" },
          { type: "收入", category: "批发销售", amount: "+¥ 12,800", order: "出库单 CK-0519-003", delay: 0.3, tone: "emerald" },
        ].map((row, i) => (
          <div
            key={i}
            className="rounded-lg bg-white px-3 py-2.5 shadow-sm"
            style={{ animation: `fade-in-up 0.4s ${row.delay}s both` }}
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className={`rounded-full px-1.5 py-0.5 text-[9px] font-medium ${row.type === "收入" ? "bg-emerald-50 text-emerald-600" : "bg-neutral-100 text-neutral-500"}`}>
                  {row.type}
                </span>
                <span className="text-[11px] text-neutral-500">{row.category}</span>
              </div>
              <span className={`text-[12px] font-mono font-semibold tabular-nums ${row.type === "收入" ? "text-emerald-600" : "text-[#111111]"}`}>
                {row.amount}
              </span>
            </div>
            <div className="mt-1.5 flex items-center gap-1.5">
              <span className="rounded bg-neutral-100 px-1.5 py-0.5 text-[9px] text-neutral-500">关联单据</span>
              <span className="text-[10px] font-mono text-neutral-400">{row.order}</span>
            </div>
          </div>
        ))}
      </div>
      {/* 账户余额浮动卡片 */}
      <div
        className="absolute bottom-3 right-3 rounded-lg border border-neutral-200 bg-white px-3 py-2 shadow-lg"
        style={{ animation: "slide-in-right 0.6s 0.6s both" }}
      >
        <p className="text-[10px] text-neutral-400">资金账户余额</p>
        <p className="mt-0.5 text-[13px] font-mono font-semibold text-[#111111]">¥ 482,650</p>
      </div>
    </div>
  );
}

/* ========================================================================
   FEATURE SHOWCASE — Interactive Vertical Tabs (Fixed Height)
   ======================================================================== */
function FeatureShowcase() {
  const [activeIndex, setActiveIndex] = useState(0);

  return (
    <section id="features" className="bg-white">
      <div className="mx-auto max-w-7xl px-6 py-32 sm:px-10 lg:px-16">
        {/* Header */}
        <div className="mb-16 text-center">
          <SectionEyebrow icon={<Layers size={12} />} label="核心功能" />
          <h2 className="mx-auto mt-2 text-[32px] font-semibold leading-[1.15] tracking-tight text-[#111111] sm:text-[44px] lg:text-[52px]">
            五大功能，覆盖门店全链路。
          </h2>
        </div>

        {/* Grid: left tabs + right viewport */}
        <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12">
          {/* Left: compact vertical tab list */}
          <div className="col-span-1 lg:col-span-5">
            <div className="flex flex-col gap-4">
              {features.map((feature, i) => {
                const Icon = feature.icon;
                const isActive = activeIndex === i;

                return (
                  <div
                    key={feature.id}
                    className={`cursor-pointer rounded-2xl border p-5 transition-all duration-500 ${
                      isActive
                        ? "border-slate-200 bg-white opacity-100 shadow-xl shadow-slate-200/50"
                        : "border-transparent bg-transparent opacity-50 hover:opacity-80"
                    }`}
                    style={{ transitionTimingFunction: EASE_PREMIUM }}
                    onClick={() => setActiveIndex(i)}
                    onMouseEnter={() => setActiveIndex(i)}
                  >
                    <div className="flex items-center gap-3.5">
                      <div
                        className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition-all duration-500 ${
                          isActive
                            ? "bg-[#111111] text-white"
                            : "bg-neutral-100 text-neutral-400"
                        }`}
                        style={{ transitionTimingFunction: EASE_PREMIUM }}
                      >
                        <Icon size={18} strokeWidth={1.5} />
                      </div>
                      <div className="min-w-0">
                        <h4
                          className={`text-[15px] font-semibold tracking-tight transition-colors duration-500 ${
                            isActive ? "text-slate-900" : "text-slate-500"
                          }`}
                        >
                          {feature.label}
                        </h4>
                        <p
                          className={`mt-0.5 text-[13px] transition-colors duration-500 ${
                            isActive ? "text-slate-500" : "text-slate-400"
                          }`}
                        >
                          {feature.points[0].text}
                        </p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Right: fixed image window with smooth cross-fade */}
          <div className="col-span-1 lg:col-span-7">
            <MacWindow
              title={features[activeIndex].label.replace(/^\d+\s/, "")}
            >
              <div className="relative aspect-[16/10] w-full overflow-hidden bg-neutral-100">
                {features.map((feature, i) => (
                  <div
                    key={feature.id}
                    className="absolute inset-0 transition-opacity duration-500"
                    style={{
                      opacity: activeIndex === i ? 1 : 0,
                      transitionTimingFunction: EASE_PREMIUM,
                    }}
                  >
                    <Image
                      src={feature.image}
                      alt={feature.label}
                      fill
                      className="object-cover object-left-top"
                      sizes="(max-width: 1024px) 100vw, 640px"
                    />
                  </div>
                ))}
              </div>
            </MacWindow>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ========================================================================
   BEFORE & AFTER — 降维打击对比区
   ======================================================================== */
function WorkflowSection() {
  return (
    <section id="workflow" className="bg-white">
      <div className="mx-auto max-w-7xl px-6 py-24 lg:px-8">
        {/* Header */}
        <div className="mb-16 text-center">
          <h2 className="text-4xl font-bold text-slate-900 md:text-5xl">
            从糊涂账，到一目了然。
          </h2>
          <p className="mt-4 text-lg text-slate-500">
            不再被杂乱的表格和单据裹挟，让门店经营回归轻松。
          </p>
        </div>

        {/* Bento Grid */}
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-2 lg:gap-10">
          {/* BEFORE — 过去的手工账 */}
          <div className="relative flex min-h-[480px] flex-col overflow-hidden rounded-[2.5rem] border border-slate-200 bg-slate-100 p-10 lg:p-14">
            {/* Text — top, safe zone */}
            <div className="relative z-10 shrink-0">
              <span className="mb-4 inline-block rounded-full bg-slate-200 px-3 py-1 text-sm text-slate-500">
                [ 过去 ]
              </span>
              <h3 className="mb-4 text-3xl font-bold leading-tight text-slate-800 lg:text-4xl">
                告别糊涂账与手工对账
              </h3>
              <p className="max-w-[90%] text-lg text-slate-500">
                纸质单据堆积如山，Excel 表格错乱频发，库存和账款永远对不齐。
              </p>
            </div>

            {/* Image spacer — flex-1, two overlapping images in fan style */}
            <div className="relative mt-6 min-h-[180px] flex-1">
              {/* Bottom layer — 记账图2, tilted left */}
              <div
                className="absolute bottom-2 right-24 w-[190px] sm:w-[220px]"
                style={{ transform: "translate(-8px, 8px) rotate(-8deg)" }}
              >
                <div className="overflow-hidden rounded-xl border border-slate-300/50 bg-white shadow-md">
                  <Image
                    src="/marketing/记账图2.png"
                    alt="手工记账的混乱场景"
                    width={240}
                    height={192}
                    className="h-auto w-full"
                    style={{ objectFit: "cover" }}
                  />
                </div>
              </div>

              {/* Top layer — 记账图, tilted right */}
              <div
                className="absolute bottom-0 right-0 w-[210px] sm:w-[250px]"
                style={{ transform: "translate(16px, 12px) rotate(6deg)" }}
              >
                <div className="overflow-hidden rounded-xl border border-slate-300/50 bg-white shadow-lg">
                  <Image
                    src="/marketing/记账图.png"
                    alt="手工记账的混乱场景"
                    width={260}
                    height={208}
                    className="h-auto w-full"
                    style={{ objectFit: "cover" }}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* AFTER — 数字化的 ComeBike */}
          <div className="relative flex min-h-[480px] flex-col overflow-hidden rounded-[2.5rem] border border-slate-100 bg-white p-10 shadow-[0_20px_80px_-15px_rgba(0,0,0,0.1)] lg:p-14">
            {/* Soft emerald glow */}
            <div className="absolute -bottom-32 -left-32 z-0 h-96 w-96 rounded-full bg-emerald-100/50 blur-[80px]" />

            {/* Text — top, safe zone */}
            <div className="relative z-10 shrink-0 pb-6">
              <span className="mb-4 inline-block rounded-full border border-emerald-100 bg-emerald-50 px-3 py-1 text-sm font-medium text-emerald-600">
                [ 使用 ComeBike ]
              </span>
              <h3 className="mb-4 text-3xl font-bold leading-tight text-slate-900 lg:text-4xl">
                拥抱数字化的一目了然
              </h3>
              <p className="max-w-[90%] text-lg text-slate-600">
                实时数据自动同步，库存账款一秒对齐，经营状态随时掌控。
              </p>
            </div>

            {/* Dashboard spacer — flex-1, UI sits at bottom-right */}
            <div className="relative z-0 mt-2 min-h-[220px] flex-1">
              <div
                className="absolute bottom-0 right-0 w-[230px] sm:w-[270px]"
                style={{ transform: "translate(8px, 8px)" }}
              >
                <div className="relative rounded-xl border border-white/90 bg-white/95 p-4 shadow-xl backdrop-blur-sm">
                  {/* Honor badge — inline at top, no overflow */}
                  <div className="mb-3 inline-flex items-center gap-1.5 rounded-full border border-emerald-200/80 bg-emerald-50 px-2.5 py-1 shadow-sm">
                    <div className="flex h-4 w-4 items-center justify-center rounded-full bg-emerald-500 shadow-sm shadow-emerald-200">
                      <Check size={9} className="text-white" strokeWidth={3} />
                    </div>
                    <span className="text-[9px] font-bold text-emerald-700">
                      账目平齐
                    </span>
                  </div>

                  {/* Top: Big number + trend */}
                  <div className="relative">
                    <p className="text-[10px] font-medium tracking-wide text-slate-400">
                      本月净额
                    </p>
                    <div className="mt-1 flex items-baseline gap-2">
                      <p className="text-[20px] font-bold tracking-tight text-slate-900">
                        ¥128,450
                      </p>
                      <span className="rounded-full bg-emerald-50 px-1.5 py-0.5 text-[9px] font-semibold text-emerald-600">
                        +12.4%
                      </span>
                    </div>
                    {/* Mini chart */}
                    <div className="mt-2 flex h-10 items-end gap-[3px]">
                      {[30, 45, 38, 55, 48, 72, 65, 80, 75, 92].map((h, i) => (
                        <div
                          key={i}
                          className="flex-1 rounded-t-[1px] bg-emerald-400/70"
                          style={{ height: `${h * 0.14}px` }}
                        />
                      ))}
                    </div>
                  </div>

                  {/* Divider */}
                  <div className="my-3 h-px bg-slate-100" />

                  {/* Data cards grid */}
                  <div className="relative grid grid-cols-2 gap-2">
                    <div className="rounded-lg border border-slate-100 bg-slate-50/60 p-2">
                      <p className="text-[8px] font-medium text-slate-400">
                        库存总量
                      </p>
                      <p className="mt-1 text-[12px] font-bold text-slate-800">
                        247
                      </p>
                    </div>
                    <div className="rounded-lg border border-slate-100 bg-slate-50/60 p-2">
                      <p className="text-[8px] font-medium text-slate-400">
                        未对账单
                      </p>
                      <div className="mt-1 flex items-center gap-1">
                        <p className="text-[12px] font-bold text-slate-800">0</p>
                        <div className="flex h-3 w-3 items-center justify-center rounded-full bg-emerald-100">
                          <Check
                            size={7}
                            className="text-emerald-600"
                            strokeWidth={3}
                          />
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Progress bar row */}
                  <div className="relative mt-2 rounded-lg border border-slate-100 bg-slate-50/60 p-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[8px] font-medium text-slate-400">
                        库存周转率
                      </span>
                      <span className="text-[8px] font-bold text-slate-700">
                        92%
                      </span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full w-[92%] rounded-full bg-emerald-400" />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ========================================================================
   CTA SECTION — Light floating Morandi card
   ======================================================================== */
function CTASection() {
  return (
    <section className="relative px-6 sm:px-10">
      <div className="relative mx-auto max-w-6xl">
        {/* Massive floating card */}
        <div className="relative mb-24 overflow-hidden rounded-[2.5rem] border border-white/80 bg-white/90 p-12 shadow-[0_30px_100px_-15px_rgba(0,0,0,0.12)] backdrop-blur-3xl sm:rounded-[3rem] sm:p-16 md:p-24">
          {/* Morandi glow — top-left */}
          <div
            className="pointer-events-none absolute -left-20 -top-20 h-[500px] w-[500px] rounded-full bg-blue-400/20 blur-[120px]"
            aria-hidden
          />
          {/* Morandi glow — bottom-right */}
          <div
            className="pointer-events-none absolute -bottom-20 -right-20 h-[500px] w-[500px] rounded-full bg-teal-400/20 blur-[120px]"
            aria-hidden
          />

          <div className="relative text-center">
            {/* Light badge */}
            <div className="mx-auto inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm text-slate-600 shadow-sm">
              <Check size={12} className="text-slate-400" />
              Ready for Store Ops
            </div>

            <h2 className="mx-auto mt-6 max-w-3xl text-[32px] font-bold leading-[1.1] tracking-tight text-slate-900 sm:text-[48px] lg:text-[56px]">
              把门店经营
              <br />
              从表格和口头对账里解放出来。
            </h2>

            <p className="mx-auto mt-6 max-w-xl text-[15px] leading-relaxed text-slate-500">
              先从库存、采购、销售与经营收支的核心链路跑顺，再逐步接入商品信息、车辆状态、资金账户和系统管理。
            </p>

            <div className="mt-10 flex flex-col items-center justify-center gap-4 sm:flex-row">
              {/* Primary — solid dark */}
              <Link
                href={buildRegisterHref("trial", true)}
                className="group inline-flex h-12 items-center gap-3 rounded-full bg-slate-900 pl-7 pr-1.5 text-[14px] font-medium text-white shadow-lg shadow-slate-900/20 transition-all duration-500 hover:-translate-y-1 hover:bg-slate-800"
                style={{ transitionTimingFunction: EASE_PREMIUM }}
              >
                <span>开始免费试用</span>
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-white text-slate-900 transition-transform duration-500">
                  <ArrowUpRight
                    size={16}
                    className="transition-transform duration-300 group-hover:scale-110"
                    strokeWidth={2.5}
                  />
                </span>
              </Link>

              {/* Secondary — white outline */}
              <Link
                href={PRICING_PATH}
                className="inline-flex h-12 items-center gap-2.5 rounded-full border border-slate-200 bg-white px-8 text-[14px] font-medium text-slate-700 transition-all duration-500 hover:-translate-y-1 hover:bg-slate-50"
                style={{ transitionTimingFunction: EASE_PREMIUM }}
              >
                查看订阅方案
              </Link>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ========================================================================
   5. LIGHT FOOTER — Clean ending
   ======================================================================== */
function MegaFooter() {
  const footerColumns = [
    {
      title: "产品",
      links: ["经营总览", "商品信息", "库存查看", "采购单据", "销售出库", "经营收支"],
    },
    {
      title: "解决方案",
      links: ["单店管理", "多仓协同", "批发业务", "零售门店", "连锁经营"],
    },
    {
      title: "关于公司",
      links: ["关于我们", "联系我们", "加入团队", "新闻动态", "合作伙伴"],
    },
    {
      title: "条款与政策",
      links: ["服务条款", "隐私政策", "数据安全", "SLA 保障", "退款政策"],
    },
  ];

  return (
    <footer className="border-t border-slate-200 px-6 pb-20 pt-16 sm:px-10 lg:px-16">
      <div className="mx-auto max-w-[1440px]">
        {/* 4-column grid */}
        <div className="grid grid-cols-2 gap-10 md:grid-cols-4">
          {footerColumns.map((col) => (
            <div key={col.title}>
              <h4 className="mb-5 text-sm font-semibold text-slate-900">
                {col.title}
              </h4>
              <ul className="space-y-3">
                {col.links.map((link) => (
                  <li key={link}>
                    <span className="cursor-pointer text-[13px] text-slate-500 transition-colors duration-200 hover:text-slate-900">
                      {link}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        {/* Bottom bar */}
        <div className="mt-14 border-t border-slate-200/60 pt-8">
          <div className="flex flex-col items-center justify-between gap-4 sm:flex-row">
            <div className="flex items-center gap-2">
              <div className="flex h-6 w-6 items-center justify-center rounded-md bg-slate-900">
                <span className="text-[10px] font-bold text-white">CB</span>
              </div>
              <span className="text-[13px] font-medium text-slate-500">ComeBike</span>
            </div>
            <p className="text-[12px] text-slate-400">
              © {new Date().getFullYear()} ComeBike. 电动车门店经营系统。
            </p>
          </div>
        </div>
      </div>
    </footer>
  );
}

/* ========================================================================
   MAIN EXPORT
   ======================================================================== */
export function AppleStyleLanding() {
  return (
    <main className="min-h-screen bg-white text-[#111111]">
      <HeroNav />
      <HeroSection />
      <PainPointMarquee />
      <FeatureShowcase />
      <WorkflowSection />
      <div className="w-full bg-white pt-32 pb-16">
        <CTASection />
        <MegaFooter />
      </div>
    </main>
  );
}
