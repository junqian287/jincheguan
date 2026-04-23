"use client";

import dynamic from "next/dynamic";

const ColorBendsHero = dynamic(
  () =>
    import("@/features/marketing/components/ColorBendsHero").then(
      (mod) => mod.ColorBendsHero
    ),
  {
    ssr: false,
    loading: () => <div className="min-h-screen bg-[#f6f4ef]" />,
  }
);

export function HomeHero() {
  return <ColorBendsHero />;
}
