"use client";

import { cn } from "@/shared/lib/utils";

interface BrandTabsProps {
  brands: string[];
  active: string;
  onChange: (brand: string) => void;
}

export function BrandTabs({ brands, active, onChange }: BrandTabsProps) {
  const tabs = ["全部", ...brands];

  return (
    <div className="flex flex-wrap items-center gap-2.5">
      {tabs.map((brand) => (
        <button
          key={brand}
          onClick={() => onChange(brand)}
          className={cn(
            "h-9 px-4 text-sm font-medium rounded-full border transition-all whitespace-nowrap",
            active === brand
              ? "text-blue-700 bg-blue-50 border-blue-200 shadow-sm shadow-blue-100/60"
              : "text-gray-600 bg-gray-50 border-gray-200 hover:bg-white hover:text-gray-900 hover:border-gray-300"
          )}
        >
          {brand}
        </button>
      ))}
    </div>
  );
}
