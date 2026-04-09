"use client";

import { ColorBendsHero } from "@/components/marketing/ColorBendsHero";
import { useAuth } from "@/components/layout/AuthProvider";

export default function HomePage() {
  const { isAuthenticated } = useAuth();

  return (
    <div className="bg-[#f6f4ef]">
      <ColorBendsHero isAuthenticated={isAuthenticated} />
    </div>
  );
}
