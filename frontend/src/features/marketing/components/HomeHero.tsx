"use client";

import dynamic from "next/dynamic";

const AppleStyleLanding = dynamic(
  () =>
    import("@/features/marketing/components/AppleStyleLanding").then(
      (mod) => mod.AppleStyleLanding
    ),
  {
    ssr: false,
    loading: () => <div className="min-h-screen bg-white" />,
  }
);

export function HomeHero() {
  return <AppleStyleLanding />;
}
