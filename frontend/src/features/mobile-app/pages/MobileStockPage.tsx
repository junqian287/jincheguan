"use client";

import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import type { Vehicle } from "@/features/catalog/inventory/types/vehicle";
import { useVehicles } from "@/features/catalog/inventory/hooks/useVehicles";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn } from "@/shared/lib/utils";
import { MobileVehicleCard } from "@/features/mobile-app/components/MobileVehicleCard";
import { MobileVehicleDetailSheet } from "@/features/mobile-app/components/MobileVehicleDetailSheet";

export function MobileStockPage() {
  const { user } = useAuth();
  const [search, setSearch] = useState("");
  const [selectedVehicle, setSelectedVehicle] = useState<Vehicle | null>(null);
  const showCost = hasPermission(user, "cost.view");
  const filters = useMemo(
    () => ({
      product_type: "整车",
      search,
      limit: 80,
    }),
    [search]
  );
  const vehiclesQuery = useVehicles(filters);
  const vehicles = vehiclesQuery.data?.items ?? [];

  return (
    <div className="space-y-4">
      <section className="space-y-3">
        <div className="px-1">
          <h1 className="text-[20px] font-semibold text-[#111827]">库存查看</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">
            当前列表 {vehiclesQuery.data?.total ?? 0} 个车型
          </div>
        </div>

        <label className="flex h-11 items-center gap-2 rounded-xl border border-[#e5e7eb] bg-white px-3">
          <Search size={17} className="text-[#94a3b8]" />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索车型、规格"
            className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#94a3b8]"
          />
        </label>
      </section>

      <section className="space-y-3">
        {vehiclesQuery.isLoading ? <ListNotice text="正在加载库存..." /> : null}
        {vehiclesQuery.error ? (
          <ListNotice text={errorMessage(vehiclesQuery.error)} tone="danger" />
        ) : null}
        {!vehiclesQuery.isLoading && !vehiclesQuery.error && vehicles.length === 0 ? (
          <ListNotice text="没有匹配的库存记录" />
        ) : null}
        {vehicles.map((vehicle) => (
          <MobileVehicleCard
            key={vehicle.id}
            vehicle={vehicle}
            mode="stock"
            showCost={showCost}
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
  return error instanceof Error ? error.message : "库存加载失败";
}
