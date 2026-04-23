"use client";

interface BrandTabsProps {
  brands: string[];
  active: string;
  onChange: (brand: string) => void;
}

export function BrandTabs({ brands, active, onChange }: BrandTabsProps) {
  const tabs = ["全部", ...brands];

  return (
    <div className="flex flex-wrap items-center gap-2">
      {tabs.map((brand) => {
        const isActive = active === brand;
        return (
          <button
            key={brand}
            onClick={() => onChange(brand)}
            className="h-8 px-3.5 text-[12px] font-medium transition-colors whitespace-nowrap tracking-tight"
            style={{
              borderRadius: "var(--radius-full)",
              border: `1px solid ${isActive ? "var(--color-ink)" : "var(--color-hairline)"}`,
              backgroundColor: isActive ? "var(--color-ink)" : "var(--color-surface)",
              color: isActive ? "var(--color-canvas)" : "var(--color-ink-muted)",
            }}
          >
            {brand}
          </button>
        );
      })}
    </div>
  );
}
