"use client";

import { X } from "lucide-react";
import {
  getProductTypeLabel,
  getSalePrice,
  getTotalStock,
  type Vehicle,
} from "@/features/catalog/inventory/types/vehicle";
import { formatPrice } from "@/shared/lib/utils";

interface MobileVehicleDetailSheetProps {
  vehicle: Vehicle | null;
  open: boolean;
  showCost?: boolean;
  onClose: () => void;
}

export function MobileVehicleDetailSheet({
  vehicle,
  open,
  showCost = false,
  onClose,
}: MobileVehicleDetailSheetProps) {
  if (!open || !vehicle) return null;

  const totalStock = getTotalStock(vehicle);
  const salePrice = getSalePrice(vehicle);
  const wholesalePrice = vehicle.wholesale_price ? parseFloat(vehicle.wholesale_price) : null;
  const costPrice = vehicle.cost_price ? parseFloat(vehicle.cost_price) : null;
  const stockUnit = vehicle.product_type === "整车" ? "台" : "件";
  const isBattery = vehicle.product_type === "电池";

  return (
    <div className="fixed inset-0 z-50 bg-black/35" role="presentation" onClick={onClose}>
      <div
        className="absolute inset-x-0 bottom-0 max-h-[86dvh] overflow-y-auto rounded-t-2xl bg-white p-4 pb-[calc(env(safe-area-inset-bottom)+20px)]"
        role="dialog"
        aria-modal="true"
        aria-label="商品详情"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="mb-3 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[12px] text-[#64748b]">
              {vehicle.brand} · {getProductTypeLabel(vehicle.product_type)}
            </div>
            <h2 className="mt-1 text-[18px] font-semibold text-[#111827]">{vehicle.model_name}</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭详情"
            className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-[#f3f4f6] text-[#475569]"
          >
            <X size={18} />
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <DetailMetric label="总库存" value={`${totalStock} ${stockUnit}`} />
          <DetailMetric label="零售价" value={salePrice == null ? "未填写" : `¥${formatPrice(salePrice)}`} />
          <DetailMetric label="批发价" value={wholesalePrice == null ? "未填写" : `¥${formatPrice(wholesalePrice)}`} />
          {!isBattery ? <DetailMetric label="预警值" value={`${vehicle.stock_warning} ${stockUnit}`} /> : null}
          <DetailMetric
            label="成本"
            value={!showCost ? "按权限隐藏" : costPrice == null ? "未填写" : `¥${formatPrice(costPrice)}`}
          />
        </div>

        {!isBattery ? (
          <section className="mt-5">
            <h3 className="mb-2 text-[14px] font-semibold text-[#111827]">规格信息</h3>
            <div className="rounded-xl border border-[#e5e7eb] bg-[#f8fafc] p-3 text-[13px] text-[#475569]">
              <div>分类：{[vehicle.vehicle_category, vehicle.vehicle_type].filter(Boolean).join(" · ") || "未配置"}</div>
              <div className="mt-1">电机：{vehicle.motor_power ? `${vehicle.motor_power}W` : "未配置"}</div>
              <div className="mt-1">电池：{vehicle.battery_spec || "未配置"}</div>
            </div>
          </section>
        ) : null}

        <section className="mt-5">
          <h3 className="mb-2 text-[14px] font-semibold text-[#111827]">颜色 / SKU</h3>
          <div className="space-y-2">
            {vehicle.skus.length > 0 ? (
              vehicle.skus.map((sku) => (
                <div
                  key={sku.id}
                  className="flex items-center justify-between rounded-xl border border-[#e5e7eb] px-3 py-3 text-[13px]"
                >
                  <span className="font-medium text-[#111827]">{sku.color || "标准款"}</span>
                  <span className="text-[#475569]">{sku.stock} {stockUnit}</span>
                </div>
              ))
            ) : (
              <div className="rounded-xl border border-dashed border-[#cbd5e1] px-3 py-5 text-center text-[13px] text-[#64748b]">
                暂无 SKU
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function DetailMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-[#f8fafc] p-3">
      <div className="text-[12px] text-[#64748b]">{label}</div>
      <div className="mt-1 text-[14px] font-semibold text-[#111827]">{value}</div>
    </div>
  );
}
