"use client";

import { ChevronRight, Package } from "lucide-react";
import {
  getProductTypeLabel,
  getSalePrice,
  getStockCostTotal,
  getTotalStock,
  type Vehicle,
} from "@/features/catalog/inventory/types/vehicle";
import { formatPrice } from "@/shared/lib/utils";

interface MobileVehicleCardProps {
  vehicle: Vehicle;
  mode?: "catalog" | "stock" | "search";
  showCost?: boolean;
  onOpen: (vehicle: Vehicle) => void;
}

export function MobileVehicleCard({
  vehicle,
  mode = "catalog",
  showCost = false,
  onOpen,
}: MobileVehicleCardProps) {
  const totalStock = getTotalStock(vehicle);
  const salePrice = getSalePrice(vehicle);
  const stockCostTotal = getStockCostTotal(vehicle);
  const stockUnit = vehicle.product_type === "整车" ? "台" : "件";
  const isBattery = vehicle.product_type === "电池";
  const colors = vehicle.skus
    .map((sku) => sku.color)
    .filter((color): color is string => Boolean(color));

  return (
    <button
      type="button"
      onClick={() => onOpen(vehicle)}
      className="w-full rounded-xl border border-[#e5e7eb] bg-white p-4 text-left"
    >
      <div className="flex items-start gap-3">
        <div className="grid h-11 w-11 shrink-0 place-items-center rounded-lg bg-[#f3f4f6] text-[#374151]">
          <Package size={20} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-[#eef2ff] px-2 py-0.5 text-[11px] font-medium text-[#3730a3]">
              {getProductTypeLabel(vehicle.product_type)}
            </span>
            <span className="truncate text-[12px] text-[#64748b]">{vehicle.brand}</span>
          </div>
          <div className="mt-1 truncate text-[16px] font-semibold text-[#111827]">
            {vehicle.model_name}
          </div>
          {!isBattery ? (
            <div className="mt-1 text-[12px] text-[#64748b]">
              {[vehicle.vehicle_category, vehicle.vehicle_type, vehicle.battery_spec]
                .filter(Boolean)
                .join(" · ") || "未配置规格"}
            </div>
          ) : null}
        </div>
        <ChevronRight className="mt-3 shrink-0 text-[#94a3b8]" size={18} />
      </div>

      <div
        className={`mt-3 grid gap-2 text-[12px] ${
          mode === "stock" && !showCost ? "grid-cols-1" : "grid-cols-2"
        }`}
      >
        <CardMetric label={mode === "catalog" ? "总库存" : "当前库存"} value={`${totalStock} ${stockUnit}`} />
        {mode === "stock" ? (
          showCost ? (
            <CardMetric
              label="库存进价总额"
              value={stockCostTotal == null ? "未填" : `¥${formatPrice(stockCostTotal)}`}
            />
          ) : null
        ) : (
          <CardMetric label="售价" value={salePrice == null ? "未填" : `¥${formatPrice(salePrice)}`} />
        )}
      </div>

      {colors.length > 0 ? (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {colors.slice(0, 4).map((color) => (
            <span key={color} className="rounded-full bg-[#f8fafc] px-2 py-0.5 text-[11px] text-[#475569]">
              {color}
            </span>
          ))}
          {colors.length > 4 ? (
            <span className="rounded-full bg-[#f8fafc] px-2 py-0.5 text-[11px] text-[#475569]">
              +{colors.length - 4}
            </span>
          ) : null}
        </div>
      ) : null}
    </button>
  );
}

function CardMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f8fafc] px-2.5 py-2">
      <div className="text-[#94a3b8]">{label}</div>
      <div className="mt-0.5 truncate font-medium text-[#111827]">{value}</div>
    </div>
  );
}
