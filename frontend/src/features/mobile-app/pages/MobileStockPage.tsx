"use client";

import { useMemo, useState } from "react";
import type { Vehicle } from "@/features/catalog/inventory/types/vehicle";
import { getTotalStock } from "@/features/catalog/inventory/types/vehicle";
import { useVehicles } from "@/features/catalog/inventory/hooks/useVehicles";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { MobileVehicleCard } from "@/features/mobile-app/components/MobileVehicleCard";
import { MobileVehicleDetailSheet } from "@/features/mobile-app/components/MobileVehicleDetailSheet";
import {
  MaterialSymbol,
  MobilePageIntro,
  MobileState,
  MobileStatusPill,
  MobileSurface,
} from "@/features/mobile-app/components/MobileUi";

export function MobileStockPage() {
  const { user } = useAuth();
  const [search, setSearch] = useState("");
  const [warehouse, setWarehouse] = useState("");
  const [color, setColor] = useState("");
  const [onlyInStock, setOnlyInStock] = useState(true);
  const [selectedVehicle, setSelectedVehicle] = useState<Vehicle | null>(null);
  const showCost = hasPermission(user, "cost.view");
  const filters = useMemo(
    () => ({ product_type: "整车", search, limit: 80 }),
    [search]
  );
  const vehiclesQuery = useVehicles(filters);
  const sourceVehicles = useMemo(
    () => vehiclesQuery.data?.items ?? [],
    [vehiclesQuery.data?.items]
  );
  const warehouses = useMemo(
    () =>
      Array.from(
        new Set(
          sourceVehicles.flatMap((vehicle) =>
            (vehicle.warehouse_stocks ?? []).map((stock) => stock.warehouse_name)
          )
        )
      ).sort(),
    [sourceVehicles]
  );
  const colors = useMemo(
    () =>
      Array.from(
        new Set(
          sourceVehicles.flatMap((vehicle) =>
            vehicle.skus.map((sku) => sku.color).filter((item): item is string => Boolean(item))
          )
        )
      ).sort(),
    [sourceVehicles]
  );
  const vehicles = useMemo(
    () =>
      sourceVehicles.filter((vehicle) => {
        if (onlyInStock && getTotalStock(vehicle) <= 0) return false;
        if (
          warehouse &&
          !(vehicle.warehouse_stocks ?? []).some(
            (stock) => stock.warehouse_name === warehouse && stock.quantity > 0
          )
        ) {
          return false;
        }
        if (color && !vehicle.skus.some((sku) => sku.color === color && sku.stock > 0)) return false;
        return true;
      }),
    [color, onlyInStock, sourceVehicles, warehouse]
  );
  const stockTotal = vehicles.reduce((sum, vehicle) => sum + getTotalStock(vehicle), 0);

  return (
    <div className="space-y-4">
      <MobilePageIntro
        eyebrow="实时库存"
        title="库存车辆"
        description="按仓库、颜色和车型筛选当前可用整车。"
        action={<MobileStatusPill tone="blue">{stockTotal} 台</MobileStatusPill>}
      />

      <MobileSurface className="space-y-3 p-3.5">
        <label className="flex h-11 items-center gap-2 rounded-[12px] border border-[#dfe4eb] bg-[#f9fafb] px-3">
          <MaterialSymbol name="search" size={20} className="text-[#8490a1]" />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索品牌、车型或规格"
            className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#9aa3b1]"
          />
          {search ? (
            <button type="button" onClick={() => setSearch("")} aria-label="清空搜索">
              <MaterialSymbol name="cancel" size={18} className="text-[#9aa3b1]" />
            </button>
          ) : null}
        </label>

        <div className="grid grid-cols-2 gap-2">
          <FilterSelect label="全部仓库" value={warehouse} items={warehouses} onChange={setWarehouse} />
          <FilterSelect label="全部颜色" value={color} items={colors} onChange={setColor} />
        </div>

        <label className="flex min-h-9 items-center justify-between rounded-[10px] bg-[#f5f7fa] px-3 text-[12px] text-[#596579]">
          只看有库存
          <input
            type="checkbox"
            checked={onlyInStock}
            onChange={(event) => setOnlyInStock(event.target.checked)}
            className="h-4 w-4 accent-[#244f8f]"
          />
        </label>
      </MobileSurface>

      <div className="flex items-center justify-between px-1 text-[11px] text-[#7a8394]">
        <span>{vehicles.length} 个车型</span>
        <span>点击车型查看仓库、颜色与车架号</span>
      </div>

      <section className="space-y-3">
        {vehiclesQuery.isLoading ? (
          <MobileState icon="progress_activity" title="正在同步库存" text="请稍候，正在读取最新库存数据。" />
        ) : null}
        {vehiclesQuery.error ? (
          <MobileState
            icon="cloud_off"
            title="库存加载失败"
            text={errorMessage(vehiclesQuery.error)}
            tone="danger"
          />
        ) : null}
        {!vehiclesQuery.isLoading && !vehiclesQuery.error && vehicles.length === 0 ? (
          <MobileState icon="inventory_2" title="没有匹配库存" text="请调整仓库、颜色或搜索条件。" />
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

function FilterSelect({
  label,
  value,
  items,
  onChange,
}: {
  label: string;
  value: string;
  items: string[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="relative block">
      <select
        aria-label={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-10 w-full appearance-none rounded-[10px] border border-[#dfe4eb] bg-white px-3 pr-8 text-[12px] text-[#465166] outline-none"
      >
        <option value="">{label}</option>
        {items.map((item) => (
          <option key={item} value={item}>{item}</option>
        ))}
      </select>
      <MaterialSymbol
        name="expand_more"
        size={18}
        className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a93a3]"
      />
    </label>
  );
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "库存加载失败";
}
