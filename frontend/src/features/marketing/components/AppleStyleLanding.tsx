"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import {
  ArrowUpRight,
  BarChart3,
  ChevronDown,
  Layers,
  Menu,
  QrCode,
  Route,
  ShieldCheck,
  Sparkles,
  X,
  type LucideIcon,
} from "lucide-react";
import { LOGIN_PATH } from "@/shared/auth";
import { useAutoHideHeader } from "@/shared/layout/hooks/useAutoHideHeader";
import { cn } from "@/shared/lib/utils";
import { ProductLogo } from "@/shared/ui/ProductLogo";

const EASE_PREMIUM = "cubic-bezier(0.16, 1, 0.3, 1)";

/* ========================================================================
   NAVIGATION
   ======================================================================== */
const marketingNavLinks = [
  { label: "核心模块", href: "#features" },
  { label: "使用场景", href: "#pain-points" },
] as const;

function MarketingNavLink({
  href,
  label,
  className,
  onClick,
}: {
  href: string;
  label: string;
  className: string;
  onClick?: () => void;
}) {
  if (href.startsWith("#")) {
    return (
      <a href={href} onClick={onClick} className={className}>
        {label}
      </a>
    );
  }

  return (
    <Link href={href} onClick={onClick} className={className}>
      {label}
    </Link>
  );
}

function WechatConsultDropdown({
  buttonLabel,
  buttonClassName,
  panelClassName,
}: {
  buttonLabel: string;
  buttonClassName: string;
  panelClassName: string;
}) {
  const [consultOpen, setConsultOpen] = useState(false);
  const [qrMissing, setQrMissing] = useState(false);

  return (
    <div className="relative w-full md:w-auto">
      <button
        type="button"
        aria-controls="wechat-consult-panel"
        aria-expanded={consultOpen}
        onClick={() => setConsultOpen((open) => !open)}
        className={buttonClassName}
      >
        <span>{buttonLabel}</span>
        <ChevronDown
          size={14}
          strokeWidth={2}
          className={cn(
            "transition-transform duration-200",
            consultOpen ? "rotate-180" : "rotate-0"
          )}
          aria-hidden
        />
      </button>

      {consultOpen ? (
        <div
          id="wechat-consult-panel"
          className={cn(
            "z-[70] overflow-hidden rounded-2xl border border-black/10 bg-white p-4 text-left shadow-[0_24px_80px_rgba(0,0,0,0.16)]",
            panelClassName
          )}
        >
          <div className="mb-3 flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#111111] text-white">
              <QrCode size={15} strokeWidth={2} />
            </span>
            <div>
              <p className="text-[13px] font-semibold text-[#111111]">微信添加好友</p>
              <p className="text-[11px] text-neutral-500">扫码联系开通账号</p>
            </div>
          </div>

          <div className="flex aspect-square w-full items-center justify-center rounded-xl border border-neutral-100 bg-neutral-50">
            {qrMissing ? (
              <div className="flex flex-col items-center gap-2 px-4 text-center text-neutral-500">
                <QrCode size={34} strokeWidth={1.5} />
                <span className="text-[12px] leading-5">微信二维码待配置</span>
              </div>
            ) : (
              <Image
                src="/contact/wechat-friend-qr.png"
                alt="微信好友二维码"
                width={184}
                height={184}
                className="h-full w-full rounded-xl object-cover"
                onError={() => setQrMissing(true)}
                unoptimized
              />
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function HeroNav() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const headerHidden = useAutoHideHeader({
    enabled: !mobileMenuOpen,
    delta: 10,
    revealOffset: 84,
  });

  return (
    <header
      className={cn(
        "fixed inset-x-0 top-0 z-50 bg-white/90 backdrop-blur-2xl transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] motion-reduce:transition-none",
        headerHidden ? "-translate-y-full" : "translate-y-0"
      )}
    >
      <nav className="mx-auto flex h-[72px] max-w-[1920px] items-center justify-between px-5 sm:px-8 lg:px-[60px]">
        <Link href="/" className="flex min-w-0 items-center" aria-label="回到金车管首页">
          <ProductLogo alt="" priority className="h-8 w-auto" />
          <span className="sr-only">金车管</span>
        </Link>

        <div className="hidden items-center gap-1 md:flex">
          {marketingNavLinks.map((item) => (
            <MarketingNavLink
              key={item.label}
              href={item.href}
              label={item.label}
              className="rounded-full px-4 py-2 text-[15px] font-medium text-[#181E25] transition-colors duration-300 hover:bg-[#F7F8FA]"
            />
          ))}
        </div>

        <div className="hidden items-center gap-3 md:flex">
          <WechatConsultDropdown
            buttonLabel="开通咨询"
            buttonClassName="inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-[14px] font-medium text-neutral-600 transition-colors duration-300 hover:bg-[#F7F8FA] hover:text-[#111111]"
            panelClassName="absolute right-0 top-[calc(100%+12px)] w-[232px]"
          />
          <Link
            href={LOGIN_PATH}
            className="inline-flex h-11 items-center justify-center rounded-full bg-[#F3F3F3] px-7 text-[15px] font-medium text-[#181E25] transition-colors duration-300 hover:bg-[#EDEDED]"
          >
            登录
          </Link>
        </div>

        <div className="flex items-center gap-2 md:hidden">
          <Link
            href={LOGIN_PATH}
            className="inline-flex h-10 items-center justify-center rounded-full bg-[#F3F3F3] px-5 text-[14px] font-medium text-[#181E25]"
          >
            登录
          </Link>
          <button
            type="button"
            aria-label={mobileMenuOpen ? "关闭导航菜单" : "打开导航菜单"}
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((open) => !open)}
            className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-[#F3F3F3] text-[#181E25] transition-colors duration-300 hover:bg-[#EDEDED]"
          >
            {mobileMenuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </nav>

      <div
        className={cn(
          "overflow-hidden bg-white/95 transition-[max-height,opacity] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] md:hidden",
          mobileMenuOpen ? "max-h-80 opacity-100" : "max-h-0 opacity-0"
        )}
      >
        <div className="space-y-1 px-5 py-4">
          {marketingNavLinks.map((item) => (
            <MarketingNavLink
              key={item.label}
              href={item.href}
              label={item.label}
              onClick={() => setMobileMenuOpen(false)}
              className="block rounded-xl px-4 py-3 text-[15px] font-medium text-[#181E25] transition-colors duration-200 hover:bg-[#F7F8FA]"
            />
          ))}
          <WechatConsultDropdown
            buttonLabel="微信联系开通"
            buttonClassName="mt-2 inline-flex h-11 w-full items-center justify-center gap-1.5 rounded-full bg-[#111111] px-5 text-[14px] font-medium text-white"
            panelClassName="mt-3 w-full"
          />
        </div>
      </div>
    </header>
  );
}

/* ========================================================================
   HERO SECTION
   ======================================================================== */
function HeroSection() {
  return (
    <section className="relative flex h-screen flex-col items-center justify-center overflow-hidden bg-white px-6">
      {/* ═══════════════════════════════════════════════════════════════
         巨物拼贴层：超大车辆 + 边缘裁切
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
      </div>

      {/* ═══════════════════════════════════════════════════════════════
         主内容（z-10，在最上层）
         ═══════════════════════════════════════════════════════════════ */}
      <div className="relative z-10 mx-auto flex w-full max-w-[860px] flex-col items-center text-center">
        <div className="flex flex-col items-center -translate-y-6">
          <h1 className="mx-auto max-w-[860px] pb-9 text-[44px] font-black leading-[0.95] tracking-tighter text-[#111111] sm:text-[64px] lg:text-[80px]">
            管理电动车门店，
            <br />
            <span className="font-semibold opacity-[0.42]" style={{ fontSize: '0.9em' }}>理应如此简单。</span>
          </h1>

          <span
            className="group mt-14 inline-flex items-center gap-2.5 rounded-full bg-[#111111] px-8 py-3.5 text-[14px] font-medium text-white transition-all duration-500 hover:-translate-y-0.5"
            style={{ transitionTimingFunction: EASE_PREMIUM }}
          >
            <span>微信联系开通</span>
            <span className="transition-transform duration-300 group-hover:translate-x-0.5">→</span>
          </span>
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
    <section id="pain-points" className="relative overflow-hidden border-y border-neutral-100 bg-[#FAFAFA]" style={{ scrollMarginTop: "96px" }}>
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
type FeatureId = "inventory" | "procurement" | "assistant" | "vehicle-status" | "finance";

const features: Array<{
  id: FeatureId;
  icon: LucideIcon;
  label: string;
  title: string;
  points: Array<{ text: string; implemented: boolean }>;
  previewLabel: string;
  demoVideo: string;
}> = [
  {
    id: "inventory",
    icon: Layers,
    label: "01 商品库存一目了然",
    title: "库存精准到每一辆车。",
    points: [
      { text: "低库存自动预警，按车型独立设置阈值", implemented: true },
      { text: "单车台账追踪车架号全生命周期", implemented: true },
    ],
    previewLabel: "库存查看中心",
    demoVideo: "/marketing/feature-demos/inventory.mp4",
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
    previewLabel: "采购入库单",
    demoVideo: "/marketing/feature-demos/procurement.mp4",
  },
  {
    id: "assistant",
    icon: Sparkles,
    label: "03 AI 助理随问随办",
    title: "让门店操作从一句话开始。",
    points: [
      { text: "查库存、查客户、开单都能直接唤起业务流程", implemented: true },
      { text: "知识库和运行回放沉淀门店经验", implemented: true },
    ],
    previewLabel: "金车管 AI 助手",
    demoVideo: "/marketing/feature-demos/assistant.mp4",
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
    previewLabel: "车辆状态看板",
    demoVideo: "/marketing/feature-demos/vehicle-status.mp4",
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
    previewLabel: "收支账本",
    demoVideo: "/marketing/feature-demos/finance.mp4",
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
          金车管 — {title}
        </div>
      </div>
      <div className="relative overflow-hidden bg-neutral-50/50">{children}</div>
    </div>
  );
}

/* ========================================================================
   FEATURE DEMO — self-playing product walkthroughs
   ======================================================================== */
function FeatureDemoAnimation({
  videoSrc,
  label,
  previewLabel,
}: {
  videoSrc: string;
  label: string;
  previewLabel: string;
}) {
  return (
    <div className="relative aspect-[16/10] w-full overflow-hidden bg-[linear-gradient(135deg,#f8fafc_0%,#ffffff_52%,#eef7f2_100%)]">
      <video
        key={videoSrc}
        className="h-full w-full object-cover"
        autoPlay
        muted
        loop
        playsInline
        preload="metadata"
        aria-label={`${label}演示动画`}
      >
        <source src={videoSrc} type="video/mp4" />
      </video>
      <div className="pointer-events-none absolute bottom-5 left-5 z-40 inline-flex items-center gap-2 rounded-full border border-white/80 bg-white/90 px-3 py-1.5 text-[11px] font-medium text-slate-700 shadow-[0_16px_36px_rgb(15_23_42_/_0.12)] backdrop-blur-md">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 shadow-[0_0_0_4px_rgb(16_185_129_/_0.12)]" />
        {previewLabel}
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
    <section id="features" className="bg-white" style={{ scrollMarginTop: "96px" }}>
      <div className="mx-auto max-w-7xl px-6 py-32 sm:px-10 lg:px-16">
        {/* Header */}
        <div className="mb-16 text-center">
          <h2 className="mx-auto text-[32px] font-semibold leading-[1.15] tracking-tight text-[#111111] sm:text-[44px] lg:text-[52px]">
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

          {/* Right: fixed animation window */}
          <div className="col-span-1 lg:col-span-7">
            <MacWindow
              title={features[activeIndex].label.replace(/^\d+\s/, "")}
            >
              <FeatureDemoAnimation
                key={features[activeIndex].id}
                videoSrc={features[activeIndex].demoVideo}
                label={features[activeIndex].label}
                previewLabel={features[activeIndex].previewLabel}
              />
            </MacWindow>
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
            <h2 className="mx-auto max-w-3xl text-[32px] font-bold leading-[1.1] tracking-tight text-slate-900 sm:text-[48px] lg:text-[56px]">
              把门店经营
              <br />
              从表格和口头对账里解放出来。
            </h2>

            <div className="mt-8 flex flex-col items-center justify-center gap-4 sm:flex-row">
              {/* Primary — solid dark */}
              <span
                className="group inline-flex h-12 items-center gap-3 rounded-full bg-slate-900 pl-7 pr-1.5 text-[14px] font-medium text-white shadow-lg shadow-slate-900/20 transition-all duration-500 hover:-translate-y-1 hover:bg-slate-800"
                style={{ transitionTimingFunction: EASE_PREMIUM }}
              >
                <span>微信联系开通</span>
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-white text-slate-900 transition-transform duration-500">
                  <ArrowUpRight
                    size={16}
                    className="transition-transform duration-300 group-hover:scale-110"
                    strokeWidth={2.5}
                  />
                </span>
              </span>

              {/* Secondary — white outline */}
              <Link
                href={LOGIN_PATH}
                className="inline-flex h-12 items-center gap-2.5 rounded-full border border-slate-200 bg-white px-8 text-[14px] font-medium text-slate-700 transition-all duration-500 hover:-translate-y-1 hover:bg-slate-50"
                style={{ transitionTimingFunction: EASE_PREMIUM }}
              >
                已有账号登录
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
              <span className="text-[13px] font-medium text-slate-500">金车管</span>
            </div>
            <p className="text-[12px] text-slate-400">
              © {new Date().getFullYear()} 金车管。电动车门店经营系统。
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
      <div className="w-full bg-white pt-32 pb-16">
        <CTASection />
        <MegaFooter />
      </div>
    </main>
  );
}
