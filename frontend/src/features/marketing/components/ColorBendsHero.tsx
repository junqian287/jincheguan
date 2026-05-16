"use client";

import Image from "next/image";
import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import {
  ArrowRight,
  BarChart3,
  Boxes,
  ClipboardList,
  FileSearch,
  FileText,
  PackageCheck,
  RefreshCw,
  Search,
  ShieldCheck,
  Truck,
  Wallet,
  Warehouse,
} from "lucide-react";
import { LOGIN_PATH, PRICING_PATH, REGISTER_PATH } from "@/shared/auth";

function buildRegisterHref(plan: string, trial = false) {
  const params = new URLSearchParams({
    next: "/dashboard",
    plan,
    billing: "monthly",
  });

  if (trial) {
    params.set("mode", "trial");
  }

  return `${REGISTER_PATH}?${params.toString()}`;
}

const metrics = [
  { label: "库存总量", value: "1,268", detail: "低库存 18 · 缺货 6" },
  { label: "库存货值", value: "¥ 8.42M", detail: "按当前商品成本汇总" },
  { label: "待处理单据", value: "42", detail: "采购、入库、退换货" },
];

const featureBlocks: Array<{
  icon: LucideIcon;
  label: string;
  title: string;
  body: string;
  points: string[];
}> = [
  {
    icon: Boxes,
    label: "Catalog & Stock",
    title: "车型、SKU、仓库和单车台账放在一张经营地图里。",
    body: "ComeBike 围绕电动车门店的真实库存设计：商品主数据、颜色 SKU、仓库库存、已录车架号车辆和未录车架号数量各归其位。",
    points: ["库存查看中心", "车架号明细", "低库存与缺货预警"],
  },
  {
    icon: ClipboardList,
    label: "Documents",
    title: "采购、入库、销售、批发、退货、换货都有清楚状态。",
    body: "业务单据不是孤立表单。确认入库增加库存，确认出库消耗库存，退换货保留原车与新车关系，让后续追溯有据可查。",
    points: ["采购下单/入库", "销售与批发出库", "采购/销售退换货"],
  },
  {
    icon: Wallet,
    label: "Finance",
    title: "收支流水能回到源单据，账目不靠口头解释。",
    body: "资金账户、财务记录和业务单据保持关联，附件和打印导出补齐日常对账场景，让门店经营从库存账延伸到资金账。",
    points: ["资金账户", "业务单据关联", "附件与单据汇总"],
  },
];

const workflowSteps: Array<{
  icon: LucideIcon;
  title: string;
  body: string;
}> = [
  { icon: FileText, title: "采购下单", body: "记录供应商、车型、颜色、数量和采购金额。" },
  { icon: PackageCheck, title: "确认入库", body: "库存增加，有车架号时写入单车台账。" },
  { icon: Truck, title: "销售/批发出库", body: "可用库存只被消耗一次，单据状态同步更新。" },
  { icon: RefreshCw, title: "退换货处理", body: "关联原车与换出新车，库存与财务留痕。" },
  { icon: BarChart3, title: "经营报表", body: "库存风险、销售结构和资金流水回到同一视图。" },
];

const screenRows = [
  ["雅迪 冠能 T5", "珠光白", "CBK-20260514-0192", "在库", "上海总仓"],
  ["爱玛 A500", "石墨灰", "CBK-20260514-0218", "待出库", "门店一仓"],
  ["台铃 超能 S", "赤陶红", "CBK-20260514-0276", "低库存", "门店二仓"],
  ["绿源 MODA", "墨绿色", "未录车架号", "可售", "上海总仓"],
];

export function ColorBendsHero() {
  return (
    <main className="min-h-screen overflow-hidden bg-canvas text-ink">
      <HeroNav />

      <section className="relative min-h-[92vh] overflow-hidden border-b border-hairline bg-[radial-gradient(circle_at_50%_0%,hsl(14_70%_96%),transparent_34%),linear-gradient(180deg,hsl(30_20%_99%)_0%,hsl(30_15%_97%)_100%)] px-5 pt-28 sm:px-8 lg:px-12">
        <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,hsl(220_13%_91%/0.45)_1px,transparent_1px),linear-gradient(to_bottom,hsl(220_13%_91%/0.45)_1px,transparent_1px)] bg-[size:48px_48px] opacity-45 [mask-image:linear-gradient(to_bottom,black,transparent_78%)]" />

        <div className="relative mx-auto grid max-w-[1440px] gap-12 lg:grid-cols-[0.92fr_1.08fr] lg:items-center">
          <div className="max-w-3xl pb-4">
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-hairline bg-surface/78 px-3 py-1.5 text-[12px] font-medium text-ink-muted shadow-xs backdrop-blur">
              <span className="h-1.5 w-1.5 rounded-full bg-accent" />
              ComeBike 电动车门店经营系统
            </div>
            <h1 className="font-display text-[50px] leading-[1.04] text-ink sm:text-[72px] lg:text-[88px]">
              <span className="block">让每一台车、</span>
              <span className="block">
                <span className="font-display-italic text-accent">每一笔账</span>
                都说
              </span>
              <span className="block">得清。</span>
            </h1>
            <p className="mt-7 max-w-2xl text-[16px] leading-8 text-ink-muted sm:text-[18px]">
              围绕电动车门店真实流程，把商品、库存、采购、销售、退换货、财务、文件和报表收进一套清晰系统。少一点猜测，多一点可追溯。
            </p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <Link
                href={buildRegisterHref("trial", true)}
                className="btn-accent h-11 px-5 text-[14px]"
              >
                开始 7 天试用
                <ArrowRight size={16} />
              </Link>
              <Link href={LOGIN_PATH} className="btn-outline h-11 px-5 text-[14px]">
                登录系统
              </Link>
            </div>
            <div className="mt-10 grid max-w-2xl grid-cols-1 gap-3 sm:grid-cols-3">
              {metrics.map((metric) => (
                <div
                  key={metric.label}
                  className="rounded-lg border border-hairline bg-surface/82 p-4 shadow-xs backdrop-blur"
                >
                  <p className="label-caps">{metric.label}</p>
                  <p className="mt-2 font-mono text-[22px] text-ink">{metric.value}</p>
                  <p className="mt-2 text-[12px] text-ink-subtle">{metric.detail}</p>
                </div>
              ))}
            </div>
          </div>

          <ProductPreview />
        </div>
      </section>

      <section id="features" className="border-b border-hairline bg-surface px-5 py-24 sm:px-8 lg:px-12">
        <div className="mx-auto max-w-[1440px]">
          <div className="max-w-3xl">
            <p className="label-caps text-accent">Operating System</p>
            <h2 className="mt-4 text-[34px] font-semibold leading-tight text-ink sm:text-[46px]">
              不是漂亮的空壳，是围着门店日常跑起来的业务中枢。
            </h2>
          </div>
          <div className="mt-12 grid gap-5 lg:grid-cols-3">
            {featureBlocks.map((feature) => (
              <article
                key={feature.title}
                className="group rounded-[10px] border border-hairline bg-canvas p-6 transition duration-300 hover:border-hairline-strong hover:bg-surface"
              >
                <div className="mb-8 flex items-center justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-md bg-accent-wash text-accent">
                    <feature.icon size={20} />
                  </div>
                  <span className="label-caps">{feature.label}</span>
                </div>
                <h3 className="text-[20px] font-semibold leading-7 text-ink">{feature.title}</h3>
                <p className="mt-4 text-[14px] leading-7 text-ink-muted">{feature.body}</p>
                <div className="mt-7 flex flex-wrap gap-2">
                  {feature.points.map((point) => (
                    <span
                      key={point}
                      className="rounded-md border border-hairline bg-surface px-2.5 py-1 text-[12px] text-ink-muted"
                    >
                      {point}
                    </span>
                  ))}
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section id="workflow" className="bg-canvas px-5 py-24 sm:px-8 lg:px-12">
        <div className="mx-auto max-w-[1440px]">
          <div className="grid gap-10 lg:grid-cols-[0.72fr_1.28fr] lg:items-start">
            <div className="lg:sticky lg:top-28">
              <p className="label-caps text-accent">Traceable Flow</p>
              <h2 className="mt-4 text-[34px] font-semibold leading-tight text-ink sm:text-[44px]">
                从采购到报表，库存和财务都能回到源单据。
              </h2>
              <p className="mt-5 max-w-md text-[15px] leading-7 text-ink-muted">
                高风险动作需要明确状态变化。ComeBike 把确认、作废、退货、换货、收付款都放进可追溯流程里。
              </p>
            </div>

            <div className="grid gap-3">
              {workflowSteps.map((step, index) => (
                <div
                  key={step.title}
                  className="grid gap-5 rounded-[10px] border border-hairline bg-surface p-5 shadow-xs sm:grid-cols-[56px_1fr_120px] sm:items-center"
                >
                  <div className="flex h-11 w-11 items-center justify-center rounded-md bg-surface-muted text-ink">
                    <step.icon size={20} />
                  </div>
                  <div>
                    <h3 className="text-[17px] font-semibold text-ink">{step.title}</h3>
                    <p className="mt-1 text-[13px] leading-6 text-ink-muted">{step.body}</p>
                  </div>
                  <div className="font-mono text-[13px] text-ink-subtle sm:text-right">
                    STEP {String(index + 1).padStart(2, "0")}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section id="cta" className="relative overflow-hidden bg-rail px-5 py-24 text-rail-ink sm:px-8 lg:px-12">
        <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,hsl(220_10%_16%/0.7)_1px,transparent_1px),linear-gradient(to_bottom,hsl(220_10%_16%/0.7)_1px,transparent_1px)] bg-[size:56px_56px] opacity-35" />
        <div className="relative mx-auto grid max-w-[1440px] gap-10 lg:grid-cols-[1fr_auto] lg:items-end">
          <div>
            <p className="label-caps-rail text-accent-wash-strong">Ready for Store Ops</p>
            <h2 className="mt-4 max-w-3xl text-[38px] font-semibold leading-tight text-rail-ink sm:text-[56px]">
              把门店经营从表格和口头对账里解放出来。
            </h2>
            <p className="mt-5 max-w-2xl text-[15px] leading-7 text-rail-ink-muted">
              先从库存、采购、销售与财务的核心链路跑顺，再逐步接入文件、权限、审计和报表。
            </p>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row">
            <Link
              href={PRICING_PATH}
              className="inline-flex h-11 items-center justify-center rounded-md bg-rail-ink px-5 text-[14px] font-medium text-rail transition hover:bg-white"
            >
              查看订阅方案
            </Link>
            <Link
              href={buildRegisterHref("trial", true)}
              className="inline-flex h-11 items-center justify-center gap-2 rounded-md border border-rail-hairline px-5 text-[14px] font-medium text-rail-ink transition hover:bg-rail-elevated"
            >
              免费试用
              <ArrowRight size={16} />
            </Link>
          </div>
        </div>
      </section>
    </main>
  );
}

function HeroNav() {
  return (
    <header className="fixed inset-x-0 top-0 z-50 border-b border-hairline bg-canvas/82 backdrop-blur-xl">
      <nav className="mx-auto flex h-16 max-w-[1440px] items-center justify-between px-5 sm:px-8 lg:px-12">
        <Link href="/" className="flex items-center gap-3" aria-label="回到 ComeBike 首页">
          <Image src="/brand/comebike-logo.svg" alt="" width={28} height={28} />
          <span className="font-display text-[19px] text-ink">ComeBike</span>
        </Link>
        <div className="hidden items-center gap-7 md:flex">
          <a href="#features" className="text-[13px] font-medium text-ink-muted transition hover:text-ink">
            核心模块
          </a>
          <a href="#workflow" className="text-[13px] font-medium text-ink-muted transition hover:text-ink">
            业务流转
          </a>
          <Link href={PRICING_PATH} className="text-[13px] font-medium text-ink-muted transition hover:text-ink">
            订阅方案
          </Link>
          <Link href={LOGIN_PATH} className="btn-ink">
            登录
          </Link>
        </div>
        <div className="md:hidden">
          <Link href={LOGIN_PATH} className="btn-ink">
            登录
          </Link>
        </div>
      </nav>
    </header>
  );
}

function ProductPreview() {
  return (
    <div className="relative pb-10 lg:pb-0">
      <div className="absolute -right-10 top-8 hidden h-32 w-32 rounded-full border border-accent/25 bg-accent-wash blur-2xl lg:block" />
      <div className="relative rounded-[20px] border border-hairline bg-surface p-2 shadow-lg">
        <div className="overflow-hidden rounded-[14px] border border-hairline bg-canvas">
          <div className="flex h-12 items-center justify-between border-b border-hairline bg-surface px-4">
            <div className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 rounded-full bg-danger-wash ring-1 ring-danger/20" />
              <span className="h-2.5 w-2.5 rounded-full bg-warning-wash ring-1 ring-warning/20" />
              <span className="h-2.5 w-2.5 rounded-full bg-success-wash ring-1 ring-success/20" />
            </div>
            <div className="hidden h-8 w-72 items-center gap-2 rounded-md border border-hairline bg-canvas px-3 text-[12px] text-ink-subtle sm:flex">
              <Search size={14} />
              搜索车架号 / 单据 / 客户 / 供应商
            </div>
          </div>

          <div className="grid min-h-[560px] lg:grid-cols-[204px_1fr]">
            <aside className="hidden border-r border-hairline bg-sidebar p-4 lg:block">
              <p className="label-caps-sidebar mb-4">门店工作台</p>
              <SideItem icon={BarChart3} label="经营大盘" active />
              <SideItem icon={Boxes} label="商品管理" />
              <SideItem icon={Warehouse} label="库存查看" />
              <SideItem icon={ClipboardList} label="采购单据" />
              <SideItem icon={Truck} label="销售出库" />
              <SideItem icon={Wallet} label="财务记录" />
              <SideItem icon={FileSearch} label="审计日志" />
            </aside>

            <div className="min-w-0 p-4 sm:p-6">
              <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
                <div>
                  <p className="label-caps">今日经营概览</p>
                  <h2 className="mt-2 text-[24px] font-semibold text-ink sm:text-[28px]">
                    库存、单据和资金状态
                  </h2>
                </div>
                <button type="button" className="btn-accent self-start sm:self-auto">
                  新建出库单
                  <ArrowRight size={15} />
                </button>
              </div>

              <div className="grid gap-3 md:grid-cols-3">
                <MiniMetric label="今日出库" value="36" tone="ink" />
                <MiniMetric label="待确认入库" value="12" tone="warning" />
                <MiniMetric label="低库存车型" value="18" tone="danger" />
              </div>

              <div className="mt-5 grid gap-5 xl:grid-cols-[1.05fr_0.95fr]">
                <div className="rounded-[10px] border border-hairline bg-surface">
                  <div className="flex items-center justify-between border-b border-hairline px-4 py-3">
                    <h3 className="text-[14px] font-semibold text-ink">单车台账</h3>
                    <span className="rounded-md bg-success-wash px-2 py-1 text-[12px] text-success">
                      可追溯
                    </span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[580px] text-left text-[13px]">
                      <thead className="bg-surface-muted text-[11px] uppercase text-ink-subtle">
                        <tr>
                          <th className="px-4 py-3 font-medium">车型</th>
                          <th className="px-4 py-3 font-medium">颜色</th>
                          <th className="px-4 py-3 font-medium">车架号</th>
                          <th className="px-4 py-3 font-medium">状态</th>
                          <th className="px-4 py-3 font-medium">仓库</th>
                        </tr>
                      </thead>
                      <tbody>
                        {screenRows.map((row) => (
                          <tr key={row.join("-")} className="border-t border-hairline">
                            {row.map((cell, index) => (
                              <td
                                key={cell}
                                className={[
                                  "px-4 py-3 text-ink-muted",
                                  index === 2 ? "font-mono text-[12px]" : "",
                                  index === 3 ? "text-ink" : "",
                                ].join(" ")}
                              >
                                {cell}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="grid gap-5">
                  <div className="relative min-h-[220px] overflow-hidden rounded-[10px] border border-hairline bg-surface">
                    <Image
                      src="/hero/comebike-dashboard-shot.png"
                      alt="ComeBike 经营报表截图"
                      fill
                      sizes="(max-width: 1024px) 100vw, 420px"
                      className="object-cover object-left-top opacity-90"
                    />
                    <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-surface via-surface/80 to-transparent p-4 pt-16">
                      <p className="label-caps">Reporting</p>
                      <p className="mt-1 text-[14px] font-semibold text-ink">库存风险和经营指标集中查看</p>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <StatusTile icon={ShieldCheck} label="公司作用域" value="已隔离" />
                    <StatusTile icon={FileText} label="附件归档" value="可导出" />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function SideItem({
  icon: Icon,
  label,
  active = false,
}: {
  icon: LucideIcon;
  label: string;
  active?: boolean;
}) {
  return (
    <div
      className={[
        "mb-1 flex h-8 items-center gap-2.5 rounded-md px-2.5 text-[13px]",
        active ? "bg-sidebar-active text-sidebar-ink shadow-xs" : "text-sidebar-ink-muted",
      ].join(" ")}
    >
      <Icon size={16} />
      {label}
    </div>
  );
}

function MiniMetric({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "ink" | "warning" | "danger";
}) {
  const toneClass =
    tone === "warning"
      ? "bg-warning-wash text-warning"
      : tone === "danger"
        ? "bg-danger-wash text-danger"
        : "bg-surface-muted text-ink";

  return (
    <div className="rounded-[10px] border border-hairline bg-surface p-4">
      <p className="label-caps">{label}</p>
      <div className="mt-4 flex items-end justify-between">
        <p className="font-mono text-[28px] leading-none text-ink">{value}</p>
        <span className={`rounded-md px-2 py-1 text-[12px] ${toneClass}`}>实时</span>
      </div>
    </div>
  );
}

function StatusTile({
  icon: Icon,
  label,
  value,
}: {
  icon: LucideIcon;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-[10px] border border-hairline bg-surface p-4">
      <div className="mb-4 flex h-9 w-9 items-center justify-center rounded-md bg-surface-muted text-ink-muted">
        <Icon size={18} />
      </div>
      <p className="text-[12px] text-ink-subtle">{label}</p>
      <p className="mt-1 text-[15px] font-semibold text-ink">{value}</p>
    </div>
  );
}
