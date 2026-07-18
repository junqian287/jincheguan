"use client";

import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import {
  PRODUCT_TYPES,
  type ProductType,
  type Vehicle,
} from "@/features/catalog/inventory/types/vehicle";
import { useVehicles } from "@/features/catalog/inventory/hooks/useVehicles";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn } from "@/shared/lib/utils";
import { MobileVehicleCard } from "@/features/mobile-app/components/MobileVehicleCard";
import { MobileVehicleDetailSheet } from "@/features/mobile-app/components/MobileVehicleDetailSheet";

type CatalogProductType = ProductType | "全部";

const CATALOG_PRODUCT_TYPES: CatalogProductType[] = ["全部", ...PRODUCT_TYPES];

export function MobileCatalogPage() {
  const { user } = useAuth();
  const [productType, setProductType] = useState<CatalogProductType>("全部");
  const [search, setSearch] = useState("");
  const [selectedVehicle, setSelectedVehicle] = useState<Vehicle | null>(null);
  const showCost = hasPermission(user, "cost.view");
  const filters = useMemo(
    () => ({
      product_type: productType,
      search,
      limit: 80,
    }),
    [productType, search]
  );
  const { data, isLoading, error } = useVehicles(filters);
  const vehicles = data?.items ?? [];

  return (
    <div className="space-y-4">
      <section className="space-y-3">
        <div className="px-1">
          <h1 className="text-[20px] font-semibold text-[#111827]">商品档案</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">
            共 {data?.total ?? 0} 个商品
          </div>
        </div>

        <div className="flex gap-2 overflow-x-auto pb-1">
          {CATALOG_PRODUCT_TYPES.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setProductType(item)}
              className={cn(
                "h-9 shrink-0 rounded-full border px-4 text-[13px] font-medium",
                productType === item
                  ? "border-[#111827] bg-[#111827] text-white"
                  : "border-[#e5e7eb] bg-white text-[#475569]"
              )}
            >
              {item}
            </button>
          ))}
        </div>

        <label className="flex h-11 items-center gap-2 rounded-xl border border-[#e5e7eb] bg-white px-3">
          <Search size={17} className="text-[#94a3b8]" />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索商品名称、规格、所属车型"
            className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#94a3b8]"
          />
        </label>
      </section>

      <section className="space-y-3">
        {isLoading ? <ListNotice text="正在加载商品..." /> : null}
        {error ? <ListNotice text={errorMessage(error)} tone="danger" /> : null}
        {!isLoading && !error && vehicles.length === 0 ? (
          <ListNotice text="没有匹配的商品" />
        ) : null}
        {vehicles.map((vehicle) => (
          <MobileVehicleCard
            key={vehicle.id}
            vehicle={vehicle}
            mode="catalog"
            onOpen={setSelectedVehicle}
          />
        ))}
      </section>

      <MobileVehicleDetailSheet
        vehicle={selectedVehicle}
        open={selectedVehicle !== null}
        showCost={showCost}
        onClose={() => setSelectedVehicle(null)}
      />
    </div>
  );
}

function ListNotice({
  text,
  tone = "muted",
}: {
  text: string;
  tone?: "muted" | "danger";
}) {
  return (
    <div
      className={cn(
        "rounded-xl border px-4 py-6 text-center text-[13px]",
        tone === "danger"
          ? "border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]"
          : "border-dashed border-[#cbd5e1] bg-white text-[#64748b]"
      )}
    >
      {text}
    </div>
  );
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "商品加载失败";
}
