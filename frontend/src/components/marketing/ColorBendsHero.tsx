"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ParallaxHeroImages } from "@/components/ui/parallax-hero-images";
import SplitText from "@/components/marketing/SplitText";

const images = [
  "/hero/bikeflow-stock-screen.png",
  "https://assets.aceternity.com/components/3d-globe.webp",
  "/hero/bikeflow-trike.png",
  "/hero/bikeflow-dashboard-shot.png",
  "https://assets.aceternity.com/components/hero-2.webp",
  "/hero/bikeflow-right-bottom-bike.webp",
];

export function ColorBendsHero({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <section className="relative flex min-h-screen w-full items-center justify-center overflow-hidden bg-neutral-50">
      <ParallaxHeroImages images={images} variant="edge-focus" />
      <div className="relative z-10 mx-auto flex max-w-4xl flex-col items-center gap-5 px-4 text-center">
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
          href={isAuthenticated ? "/inventory" : "/login"}
          className="mt-4 inline-flex h-14 min-w-[220px] items-center justify-center gap-2 rounded-full bg-neutral-900 px-8 text-base font-medium text-white transition hover:bg-neutral-800"
        >
          Get Started
          <ArrowRight size={18} />
        </Link>
      </div>
    </section>
  );
}
