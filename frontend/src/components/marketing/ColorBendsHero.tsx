"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import CardNav, { type CardNavItem } from "@/components/ui/card-nav";
import { LOGIN_PATH, PRICING_PATH, REGISTER_PATH } from "@/lib/auth/constants";
import { ParallaxHeroImages } from "@/components/ui/parallax-hero-images";
import SplitText from "@/components/marketing/SplitText";

const images = [
  "/hero/comebike-stock-screen.png",
  "https://assets.aceternity.com/components/3d-globe.webp",
  "/hero/comebike-trike.png",
  "/hero/comebike-dashboard-shot.png",
  "https://assets.aceternity.com/components/hero-2.webp",
  "/hero/comebike-right-bottom-bike.webp",
];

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

const navItems: CardNavItem[] = [
  {
    label: "订阅方案",
    bgColor: "#171717",
    textColor: "#F8F5EE",
    links: [
      { label: "基础版", href: PRICING_PATH, ariaLabel: "查看 ComeBike 基础版订阅方案" },
      { label: "专业版", href: PRICING_PATH, ariaLabel: "查看 ComeBike 专业版订阅方案" },
      { label: "连锁版", href: PRICING_PATH, ariaLabel: "查看 ComeBike 连锁版订阅方案" },
    ],
  },
  {
    label: "免费试用",
    bgColor: "#2B2540",
    textColor: "#F8F5EE",
    links: [
      { label: "7 天试用", href: buildRegisterHref("trial", true), ariaLabel: "开始 ComeBike 七天免费试用" },
      { label: "查看价格", href: PRICING_PATH, ariaLabel: "查看 ComeBike 价格方案" },
    ],
  },
  {
    label: "联系我们",
    bgColor: "#2D3A52",
    textColor: "#F8F5EE",
    links: [
      { label: "预约演示", href: PRICING_PATH, ariaLabel: "预约 ComeBike 产品演示" },
      { label: "方案咨询", href: PRICING_PATH, ariaLabel: "咨询 ComeBike 产品方案" },
      { label: "免费试用", href: buildRegisterHref("trial", true), ariaLabel: "开始 ComeBike 免费试用" },
    ],
  },
];

export function ColorBendsHero() {
  return (
    <section className="relative flex min-h-screen w-full items-center justify-center overflow-hidden bg-neutral-50">
      <CardNav
        logo="/brand/comebike-logo.svg"
        logoAlt="ComeBike Logo"
        items={navItems}
        baseColor="rgba(255,255,255,0.78)"
        menuColor="#111827"
        ease="power3.out"
      />
      <ParallaxHeroImages images={images} variant="edge-focus" />
      <div className="relative z-10 mx-auto flex max-w-4xl flex-col items-center gap-5 px-4 pt-28 text-center md:pt-32">
        <SplitText
          text="重新定义你的经营节奏"
          tag="h1"
          splitType="chars"
          delay={60}
          duration={1.3}
          ease="power3.out"
          from={{ opacity: 0, y: 36 }}
          to={{ opacity: 1, y: 0 }}
          threshold={0.15}
          rootMargin="-80px"
          textAlign="center"
          className="text-4xl font-bold tracking-tight text-neutral-800 drop-shadow-[0_0_18px_rgba(255,255,255,0.9)] md:text-6xl"
        />
        <p className="max-w-md text-neutral-600 drop-shadow-[0_0_10px_rgba(255,255,255,0.75)]">
          用一套更清楚的方式管理库存、入库、出库与经营收支。
        </p>
        <Link
          href={LOGIN_PATH}
          className="mt-4 inline-flex h-14 min-w-[220px] items-center justify-center gap-2 rounded-full bg-neutral-900 px-8 text-base font-medium text-white transition hover:bg-neutral-800"
        >
          登录系统
          <ArrowRight size={18} />
        </Link>
      </div>
    </section>
  );
}
