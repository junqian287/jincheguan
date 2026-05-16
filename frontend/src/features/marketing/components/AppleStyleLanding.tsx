"use client";

import Image from "next/image";
import Link from "next/link";
import { useRef, useEffect, useState } from "react";
import { ArrowUpRight, Layers, BarChart3, Wallet, ShieldCheck, Check, TrendingUp, Boxes } from "lucide-react";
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
    <div className="mb-8 inline-flex items-center gap-3 rounded-full border border-neutral-200/80 bg-white/70 px-4 py-1.5 text-[12px] font-medium text-neutral-500 shadow-sm backdrop-blur-sm">
      <div className="flex -space-x-2">
        <div className="h-5 w-5 rounded-full border-2 border-white bg-gradient-to-br from-neutral-300 to-neutral-400" />
        <div className="h-5 w-5 rounded-full border-2 border-white bg-gradient-to-br from-neutral-400 to-neutral-500" />
        <div className="h-5 w-5 rounded-full border-2 border-white bg-gradient-to-br from-neutral-500 to-neutral-600" />
      </div>
      <span>
        <span className="font-semibold text-[#111111]">1,200+</span> 实体门店正在使用
      </span>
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
          : "0 20px 50px -12px rgba(255,255,255,0.25)",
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
    <section className="relative flex min-h-screen items-center justify-center overflow-hidden bg-white px-6 pt-16">
      {/* 极淡灰色网格纹理 */}
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.35]"
        style={{
          backgroundImage:
            "linear-gradient(to right, #f0f0f0 1px, transparent 1px), linear-gradient(to bottom, #f0f0f0 1px, transparent 1px)",
          backgroundSize: "64px 64px",
        }}
      />

      {/* 呼吸光晕 */}
      <div
        className="pointer-events-none absolute left-1/2 top-1/2 h-[600px] w-[600px] -translate-x-1/2 -translate-y-1/2 rounded-full"
        style={{
          animation: "breathe 8s ease-in-out infinite",
          background: "radial-gradient(circle, rgba(245,245,245,0.9) 0%, rgba(250,250,250,0.4) 40%, transparent 70%)",
        }}
      />

      {/* 悬浮微型卡片 */}
      <FloatingMicroCards />

      <div className="relative z-10 mx-auto max-w-5xl text-center">
        {/* 社会认同 */}
        <SocialProofBadge />

        <h1 className="mx-auto max-w-4xl text-[44px] font-black leading-[1.05] tracking-tighter text-[#111111] sm:text-[64px] lg:text-[84px]">
          管理电动车门店。
          <br />
          <span className="text-neutral-400">理应如此简单。</span>
        </h1>

        <p className="mx-auto mt-8 max-w-2xl text-[16px] leading-[1.7] text-neutral-500 sm:text-[18px]">
          专为电动车门店打造的业务中枢，告别纸质单据与手工对账，将进销存与财务数据无缝串联。
          <br className="hidden sm:block" />
          每一台车在哪，每一笔钱怎么赚的，一目了然。
        </p>

        <div className="mt-12 flex flex-col items-center justify-center gap-4 sm:flex-row">
          <NestedCtaButton href={buildRegisterHref("trial", true)} label="开始免费试用" variant="dark" />
        </div>

        {/* 底部数据指标 */}
        <div className="mx-auto mt-20 grid max-w-3xl grid-cols-1 gap-px overflow-hidden rounded-2xl border border-neutral-200 bg-neutral-200 sm:grid-cols-3">
          {[
            { label: "库存总量", value: "1,268", detail: "低库存 18 · 缺货 6" },
            { label: "库存货值", value: "¥ 8.42M", detail: "按当前商品成本汇总" },
            { label: "待处理单据", value: "42", detail: "采购、入库、退换货" },
          ].map((m) => (
            <div key={m.label} className="bg-white px-6 py-7 text-center">
              <p className="text-[11px] font-medium uppercase tracking-widest text-neutral-400">{m.label}</p>
              <p className="mt-2 text-[28px] font-semibold tracking-tight text-[#111111]">{m.value}</p>
              <p className="mt-1 text-[12px] text-neutral-400">{m.detail}</p>
            </div>
          ))}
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
  const trackRef = useRef<HTMLDivElement>(null);
  const [isPaused, setIsPaused] = useState(false);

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
          ref={trackRef}
          className="flex w-max gap-4"
          style={{
            animation: isPaused ? "none" : "marquee 40s linear infinite",
          }}
          onMouseEnter={() => setIsPaused(true)}
          onMouseLeave={() => setIsPaused(false)}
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
    id: "catalog",
    icon: Layers,
    label: "01 商品库存一目了然",
    title: "库存精准到每一辆车。",
    description:
      "整车、配件、电瓶分门别类，每款车按颜色拆成 SKU。哪些颜色缺货、哪些低于预警线，一眼就能看到。每辆车从入库到卖出，车架号全程跟着走，不会张冠李戴。",
    points: [
      "低库存自动预警（每款车型独立设置 stock_warning 预警值）",
      "单车台账追踪每辆车的车架号（VehicleUnit 从入库到出库全生命周期）",
    ],
    image: "/hero/comebike-stock-screen.png",
  },
  {
    id: "documents",
    icon: BarChart3,
    label: "02 采购入库自动关联",
    title: "采购一单到底。",
    description:
      "向供应商下了多少台、什么颜色、每台进价多少钱，一张采购单写清楚。确认入库后库存自动增加，车架号一批批扫进去。采购退货、换货也能原单关联，不用重新填表。",
    points: [
      "入库自动增加库存并记录变动轨迹（StockMovement 记录变动前后数量）",
      "车架号批量录入，单车台账自动生成（frame_numbers JSON 数组批量管理）",
    ],
    image: "/hero/comebike-dashboard-shot.png",
  },
  {
    id: "finance",
    icon: Wallet,
    label: "03 销售出库不丢单",
    title: "卖车收钱一笔不漏。",
    description:
      "零售和批发分开管，出库单里写清楚客户、车型、颜色、数量和单价。确认出库后库存实时扣减，收了多少钱、还欠多少，当场就记下来。销售退货、换货也能关联原出库单，责任清楚。",
    points: [
      "出库自动扣减库存并生成变动记录（quantity_before → quantity_after）",
      "收款金额实时记录（received_amount 字段，应收实收一目了然）",
    ],
    image: "/hero/comebike-stock-screen.png",
  },
  {
    id: "security",
    icon: ShieldCheck,
    label: "04 收支流水回到单据",
    title: "每笔账都查得到根。",
    description:
      "每笔收入和支出都挂上对应的单据编号，是哪张出库单、哪张入库单一查就知道。多资金账户分开管，账户余额自动算，月底对账不用翻笔记本。",
    points: [
      "财务记录关联业务单据（related_order_type + related_order_no 双向追溯）",
      "多账户余额自动汇总（Account 独立管理，收支自动更新 balance）",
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

function FeatureShowcase() {
  const [activeIndex, setActiveIndex] = useState(0);
  const sectionRef = useRef<HTMLDivElement>(null);
  const itemRefs = useRef<(HTMLDivElement | null)[]>([]);

  useEffect(() => {
    const observers: IntersectionObserver[] = [];
    itemRefs.current.forEach((el, i) => {
      if (!el) return;
      const observer = new IntersectionObserver(
        ([entry]) => {
          if (entry.isIntersecting) {
            setActiveIndex(i);
          }
        },
        { threshold: 0.5, rootMargin: "-20% 0px -40% 0px" }
      );
      observer.observe(el);
      observers.push(observer);
    });
    return () => observers.forEach((o) => o.disconnect());
  }, []);

  return (
    <section id="features" ref={sectionRef} className="relative bg-white">
      <div className="mx-auto max-w-[1440px] px-6 py-32 sm:px-10 lg:px-16">
        <div className="mb-24 text-center">
          <SectionEyebrow icon={<Layers size={12} />} label="核心功能" />
          <h2 className="mx-auto mt-2 max-w-3xl text-[32px] font-semibold leading-[1.15] tracking-tight text-[#111111] sm:text-[44px] lg:text-[52px]">
            四大功能，覆盖门店全链路。
          </h2>
        </div>

        <div className="relative lg:grid lg:grid-cols-2 lg:gap-20">
          {/* 左侧：滚动文案 */}
          <div className="space-y-[20vh]">
            {features.map((feature, i) => {
              const Icon = feature.icon;
              return (
                <div
                  key={feature.id}
                  ref={(el) => { itemRefs.current[i] = el; }}
                  className="transition-opacity duration-500"
                  style={{
                    opacity: activeIndex === i ? 1 : 0.25,
                    transitionTimingFunction: EASE_PREMIUM,
                  }}
                >
                  <div className="flex items-center gap-3.5">
                    <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-neutral-100 to-neutral-50 text-[#111111] shadow-sm ring-1 ring-neutral-200/60">
                      <Icon size={22} strokeWidth={1.5} />
                    </div>
                    <span className="text-[15px] font-semibold tracking-tight text-neutral-500">{feature.label}</span>
                  </div>
                  <h3 className="mt-6 text-[24px] font-semibold leading-[1.25] tracking-tight text-[#111111] sm:text-[30px]">
                    {feature.title}
                  </h3>
                  <p className="mt-4 text-[15px] leading-[1.7] text-neutral-500">{feature.description}</p>
                  <div className="mt-6 flex flex-wrap gap-2">
                    {feature.points.map((p) => (
                      <span
                        key={p}
                        className="rounded-full border border-neutral-200 bg-neutral-50 px-3 py-1 text-[12px] text-neutral-600"
                      >
                        {p}
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>

          {/* 右侧：Sticky 动态演示区域 */}
          <div className="hidden lg:block">
            <div className="sticky top-32">
              <FeatureDemo activeIndex={activeIndex} />

              {/* 小指示点 */}
              <div className="mt-6 flex justify-center gap-2">
                {features.map((_, i) => (
                  <button
                    key={i}
                    onClick={() => {
                      itemRefs.current[i]?.scrollIntoView({ behavior: "smooth", block: "center" });
                    }}
                    className="h-1.5 rounded-full transition-all duration-500"
                    style={{
                      width: activeIndex === i ? 24 : 8,
                      backgroundColor: activeIndex === i ? "#111111" : "#e5e5e5",
                      transitionTimingFunction: EASE_PREMIUM,
                    }}
                    aria-label={`跳转到第 ${i + 1} 个功能`}
                  />
                ))}
              </div>
            </div>
          </div>

          {/* 移动端：非 sticky 演示 */}
          <div className="mt-12 space-y-8 lg:hidden">
            {features.map((feature, i) => (
              <MacWindow key={feature.id} title={feature.label}>
                <div className="relative aspect-[16/10] w-full overflow-hidden bg-[#f8f8f8]">
                  {i === 0 && <DemoInventory />}
                  {i === 1 && <DemoPurchase />}
                  {i === 2 && <DemoSales />}
                  {i === 3 && <DemoFinance />}
                </div>
              </MacWindow>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

/* ========================================================================
   WORKFLOW SECTION — Hover Tabs + 右侧动态视觉
   ======================================================================== */
const workflowSteps = [
  { num: "01", title: "采购下单", desc: "向供应商下单，车型、颜色、数量、金额写清楚。", image: "/hero/comebike-stock-screen.png" },
  { num: "02", title: "确认入库", desc: "库存自动增加，车架号一批批扫进去。", image: "/hero/comebike-stock-screen.png" },
  { num: "03", title: "销售/批发出库", desc: "选好客户和车型，确认后库存实时扣减。", image: "/hero/comebike-dashboard-shot.png" },
  { num: "04", title: "退换货处理", desc: "关联原车与换出新车，库存与财务双向留痕。", image: "/hero/comebike-dashboard-shot.png" },
  { num: "05", title: "经营报表", desc: "盈亏、库存、风险全部集中在一页，不用翻账本。", image: "/hero/comebike-dashboard-shot.png" },
];

function WorkflowSection() {
  const [activeStep, setActiveStep] = useState(0);

  return (
    <section id="workflow" className="border-t border-neutral-100 bg-[#FAFAFA] px-6 py-32 sm:px-10 lg:px-16">
      <div className="mx-auto max-w-[1440px]">
        <div className="mb-16 text-center">
          <SectionEyebrow icon={<BarChart3 size={12} />} label="业务流转" />
          <h2 className="mx-auto mt-2 max-w-3xl text-[32px] font-semibold leading-[1.15] tracking-tight text-[#111111] sm:text-[44px] lg:text-[52px]">
            五步跑通门店全链路。
          </h2>
        </div>

        <div className="grid gap-10 lg:grid-cols-[2fr_3fr] lg:items-center">
          {/* 左侧：交互 Tabs */}
          <div className="relative">
            {/* 垂直进度线 */}
            <div
              className="absolute left-[27px] top-5 bottom-5 w-px bg-neutral-200"
              style={{ transitionTimingFunction: EASE_PREMIUM }}
            >
              {/* 动态进度填充 */}
              <div
                className="w-full bg-[#111111] transition-all duration-700"
                style={{
                  height: `${((activeStep) / (workflowSteps.length - 1)) * 100}%`,
                  transitionTimingFunction: EASE_PREMIUM,
                }}
              />
            </div>

            <div className="relative space-y-1">
              {workflowSteps.map((step, i) => {
                const isActive = activeStep === i;
                return (
                  <button
                    key={step.num}
                    onClick={() => setActiveStep(i)}
                    onMouseEnter={() => setActiveStep(i)}
                    className="relative flex w-full items-start gap-5 rounded-xl px-4 py-5 text-left transition-all duration-500"
                    style={{
                      backgroundColor: isActive ? "#111111" : "transparent",
                      transitionTimingFunction: EASE_PREMIUM,
                    }}
                  >
                    {/* 步骤编号圆点 */}
                    <span
                      className="relative z-10 flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-[13px] font-mono transition-all duration-500"
                      style={{
                        backgroundColor: isActive ? "#ffffff" : "#f5f5f5",
                        color: isActive ? "#111111" : "#a3a3a3",
                        transitionTimingFunction: EASE_PREMIUM,
                      }}
                    >
                      {step.num}
                    </span>
                    <div className="min-w-0">
                      <h3
                        className="text-[17px] font-semibold transition-colors duration-500"
                        style={{
                          color: isActive ? "#ffffff" : "#111111",
                          transitionTimingFunction: EASE_PREMIUM,
                        }}
                      >
                        {step.title}
                      </h3>
                      <p
                        className="mt-1 text-[14px] leading-relaxed transition-colors duration-500"
                        style={{
                          color: isActive ? "#a3a3a3" : "#737373",
                          transitionTimingFunction: EASE_PREMIUM,
                        }}
                      >
                        {step.desc}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* 右侧：玻璃态动态视觉 */}
          <div className="relative">
            <div className="relative overflow-hidden rounded-[20px] border border-white/20 bg-white/60 shadow-[0_32px_80px_-24px_rgba(0,0,0,0.12)] backdrop-blur-xl">
              {/* Mac 标题栏 */}
              <div className="flex h-9 items-center gap-2 border-b border-neutral-200/60 bg-white/60 px-4">
                <div className="flex items-center gap-1.5">
                  <span className="h-3 w-3 rounded-full bg-[#ff5f57] ring-1 ring-black/5" />
                  <span className="h-3 w-3 rounded-full bg-[#febc2e] ring-1 ring-black/5" />
                  <span className="h-3 w-3 rounded-full bg-[#28c840] ring-1 ring-black/5" />
                </div>
                <div className="mx-auto flex h-6 w-48 items-center justify-center rounded-md bg-neutral-100/80 text-[11px] text-neutral-400">
                  ComeBike — {workflowSteps[activeStep].title}
                </div>
              </div>
              <div className="relative aspect-[16/10] w-full overflow-hidden bg-neutral-100">
                {workflowSteps.map((step, i) => (
                  <div
                    key={step.num}
                    className="absolute inset-0 transition-all duration-700"
                    style={{
                      opacity: activeStep === i ? 1 : 0,
                      transform: activeStep === i ? "scale(1)" : "scale(1.03)",
                      transitionTimingFunction: EASE_PREMIUM,
                    }}
                  >
                    <Image
                      src={step.image}
                      alt={step.title}
                      fill
                      className="object-cover object-left-top"
                      sizes="(max-width: 1024px) 100vw, 640px"
                    />
                  </div>
                ))}
              </div>
            </div>

            {/* 步骤指示器 */}
            <div className="mt-6 flex justify-center gap-2">
              {workflowSteps.map((_, i) => (
                <button
                  key={i}
                  onClick={() => setActiveStep(i)}
                  className="h-1.5 rounded-full transition-all duration-500"
                  style={{
                    width: activeStep === i ? 24 : 8,
                    backgroundColor: activeStep === i ? "#111111" : "#e5e5e5",
                    transitionTimingFunction: EASE_PREMIUM,
                  }}
                  aria-label={`查看第 ${i + 1} 步`}
                />
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ========================================================================
   CTA SECTION — 底部高潮反转
   ======================================================================== */
function CTASection() {
  return (
    <section className="relative overflow-hidden bg-[#111111] px-6 py-32 sm:px-10 lg:px-16">
      {/* 极淡网格纹理 */}
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.08]"
        style={{
          backgroundImage:
            "linear-gradient(to right, #333 1px, transparent 1px), linear-gradient(to bottom, #333 1px, transparent 1px)",
          backgroundSize: "64px 64px",
        }}
      />

      <div className="relative mx-auto max-w-[1440px] text-center">
        <SectionEyebrow icon={<Check size={12} />} label="Ready for Store Ops" />
        <h2 className="mx-auto mt-4 max-w-4xl text-[36px] font-semibold leading-[1.1] tracking-tight text-white sm:text-[52px] lg:text-[64px]">
          把门店经营
          <br />
          从表格和口头对账里解放出来。
        </h2>
        <p className="mx-auto mt-6 max-w-xl text-[15px] leading-[1.7] text-neutral-400">
          先从库存、采购、销售与财务的核心链路跑顺，再逐步接入文件、权限、审计和报表。
        </p>
        <div className="mt-12 flex flex-col items-center justify-center gap-4 sm:flex-row">
          <NestedCtaButton href={buildRegisterHref("trial", true)} label="开始免费试用" variant="light" />
          <Link
            href={PRICING_PATH}
            className="inline-flex h-12 items-center gap-2.5 rounded-full border border-neutral-700 bg-transparent px-8 text-[14px] font-medium text-neutral-300 transition-all duration-500 hover:-translate-y-1 hover:border-neutral-500 hover:bg-neutral-900"
            style={{ transitionTimingFunction: EASE_PREMIUM }}
          >
            查看订阅方案
          </Link>
        </div>
      </div>
    </section>
  );
}

/* ========================================================================
   5. MEGA FOOTER — 巨型页脚
   ======================================================================== */
function MegaFooter() {
  const footerColumns = [
    {
      title: "产品",
      links: ["经营总览", "商品管理", "库存查看", "采购单据", "销售出库", "财务记录"],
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
    <footer className="border-t border-neutral-200 bg-[#FAFAFA] px-6 py-16 sm:px-10 lg:px-16">
      <div className="mx-auto max-w-[1440px]">
        {/* 4 列网格 */}
        <div className="grid grid-cols-2 gap-10 md:grid-cols-4">
          {footerColumns.map((col) => (
            <div key={col.title}>
              <h4 className="text-[13px] font-semibold text-[#111111]">{col.title}</h4>
              <ul className="mt-5 space-y-3">
                {col.links.map((link) => (
                  <li key={link}>
                    <span className="cursor-pointer text-[13px] text-slate-500 transition-colors duration-200 hover:text-[#111111]">
                      {link}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        {/* 底部分割线 */}
        <div className="mt-14 border-t border-neutral-200 pt-8">
          <div className="flex flex-col items-center justify-between gap-4 sm:flex-row">
            <div className="flex items-center gap-2">
              <div className="flex h-6 w-6 items-center justify-center rounded-md bg-[#111111]">
                <span className="text-[10px] font-bold text-white">CB</span>
              </div>
              <span className="text-[13px] font-medium text-neutral-500">ComeBike</span>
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
      <CTASection />
      <MegaFooter />
    </main>
  );
}
