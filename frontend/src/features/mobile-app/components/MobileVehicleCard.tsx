"use client";

import Image from "next/image";
import { useEffect, useState } from "react";
import {
  getDisplayImage,
  getProductTypeLabel,
  getSalePrice,
  getStockCostTotal,
  getTotalStock,
  type Vehicle,
} from "@/features/catalog/inventory/types/vehicle";
import { MaterialSymbol, MobileStatusPill } from "@/features/mobile-app/components/MobileUi";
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
  const imageUrl = getDisplayImage(vehicle);
  const [imageFailed, setImageFailed] = useState(false);
  const colors = vehicle.skus
    .filter((sku) => sku.stock > 0)
    .map((sku) => sku.color || "标准款");

  useEffect(() => {
    setImageFailed(false);
  }, [imageUrl]);

  return (
    <button
      type="button"
      onClick={() => onOpen(vehicle)}
      className="w-full overflow-hidden rounded-[16px] border border-[#e4e8ef] bg-white p-3.5 text-left shadow-[0_1px_2px_rgba(16,24,40,0.025)] transition hover:border-[#cbd5e1]"
    >
      <div className="flex items-start gap-3">
        <div className="relative grid h-[74px] w-[88px] shrink-0 place-items-center overflow-hidden rounded-[12px] bg-[#f2f4f7] text-[#596579]">
          {imageUrl && !imageFailed ? (
            <Image
              src={imageUrl}
              alt={`${vehicle.brand} ${vehicle.model_name}`}
              fill
              unoptimized
              sizes="88px"
              className="object-cover"
              onError={() => setImageFailed(true)}
            />
          ) : (
            <MaterialSymbol name={vehicle.product_type === "整车" ? "two_wheeler" : "inventory_2"} size={29} />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <MobileStatusPill tone="blue">{getProductTypeLabel(vehicle.product_type)}</MobileStatusPill>
            <span className="truncate text-[11px] text-[#7a8394]">{vehicle.brand}</span>
          </div>
          <div className="mt-1.5 truncate text-[16px] font-semibold tracking-[-0.015em] text-[#253147]">
            {vehicle.model_name}
          </div>
          <div className="mt-1 line-clamp-1 text-[11px] text-[#778196]">
            {isBattery
              ? vehicle.compatible_model || "通用规格"
              : [vehicle.vehicle_category, vehicle.vehicle_type, vehicle.battery_spec]
                  .filter(Boolean)
                  .join(" · ") || "未配置规格"}
          </div>
        </div>
        <MaterialSymbol name="chevron_right" size={21} className="mt-6 text-[#9aa3b1]" />
      </div>

      <div className="mt-3 flex items-end justify-between gap-3 border-t border-[#eef1f5] pt-3">
        <div>
          <div className="text-[10px] text-[#8a93a3]">当前库存</div>
          <div className="mt-0.5 text-[17px] font-semibold tabular-nums text-[#244f8f]">
            {totalStock} <span className="text-[11px] font-medium">{stockUnit}</span>
          </div>
        </div>
        <div className="min-w-0 text-right">
          <div className="text-[10px] text-[#8a93a3]">
            {mode === "stock" && showCost ? "库存进价总额" : "零售价"}
          </div>
          <div className="mt-0.5 truncate text-[13px] font-semibold text-[#344054]">
            {mode === "stock" && showCost
              ? stockCostTotal == null
                ? "未填写"
                : `¥${formatPrice(stockCostTotal)}`
              : salePrice == null
                ? "未填写"
                : `¥${formatPrice(salePrice)}`}
          </div>
        </div>
      </div>

      {colors.length > 0 ? (
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {colors.slice(0, 4).map((color) => (
            <span key={color} className="rounded-full bg-[#f2f4f7] px-2 py-1 text-[10px] text-[#596579]">
              {color}
            </span>
          ))}
          {colors.length > 4 ? (
            <span className="rounded-full bg-[#f2f4f7] px-2 py-1 text-[10px] text-[#596579]">
              +{colors.length - 4}
            </span>
          ) : null}
        </div>
      ) : null}
    </button>
  );
}
