"use client";

import Image from "next/image";
import { useEffect, useState } from "react";
import { useVehicleUnits } from "@/features/catalog/inventory/hooks/useVehicles";
import {
  getDisplayImage,
  getProductTypeLabel,
  getSalePrice,
  getTotalStock,
  type Vehicle,
} from "@/features/catalog/inventory/types/vehicle";
import {
  MaterialSymbol,
  MobileSkeleton,
  MobileStatusPill,
} from "@/features/mobile-app/components/MobileUi";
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
  const unitsQuery = useVehicleUnits(vehicle?.id ?? null, open && vehicle?.product_type === "整车");
  const imageUrl = vehicle ? getDisplayImage(vehicle) : null;
  const [imageFailed, setImageFailed] = useState(false);

  useEffect(() => {
    setImageFailed(false);
  }, [imageUrl]);

  if (!open || !vehicle) return null;

  const totalStock = getTotalStock(vehicle);
  const salePrice = getSalePrice(vehicle);
  const wholesalePrice = vehicle.wholesale_price ? parseFloat(vehicle.wholesale_price) : null;
  const costPrice = vehicle.cost_price ? parseFloat(vehicle.cost_price) : null;
  const stockUnit = vehicle.product_type === "整车" ? "台" : "件";
  const isBattery = vehicle.product_type === "电池";
  return (
    <div className="fixed inset-0 z-50 bg-[#101828]/45 backdrop-blur-[2px]" role="presentation" onClick={onClose}>
      <div
        className="absolute inset-x-0 bottom-0 mx-auto max-h-[92dvh] w-full max-w-[480px] overflow-y-auto rounded-t-[24px] bg-[#f7f8fb] pb-[calc(env(safe-area-inset-bottom)+24px)]"
        role="dialog"
        aria-modal="true"
        aria-label="库存车型详情"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-[#e4e8ef] bg-white/95 px-4 py-3 backdrop-blur">
          <div>
            <div className="text-[11px] text-[#7a8394]">库存详情</div>
            <div className="text-[16px] font-semibold text-[#253147]">{vehicle.model_name}</div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭详情"
            className="grid h-10 w-10 place-items-center rounded-full bg-[#f1f4f8] text-[#596579]"
          >
            <MaterialSymbol name="close" size={21} />
          </button>
        </div>

        <div className="space-y-4 p-4">
          <section className="overflow-hidden rounded-[16px] border border-[#e4e8ef] bg-white">
            <div className="relative grid h-44 place-items-center bg-[#f1f3f6] text-[#64748b]">
              {imageUrl && !imageFailed ? (
                <Image
                  src={imageUrl}
                  alt={`${vehicle.brand} ${vehicle.model_name}`}
                  fill
                  unoptimized
                  sizes="448px"
                  className="object-cover"
                  onError={() => setImageFailed(true)}
                />
              ) : (
                <MaterialSymbol name="two_wheeler" size={48} />
              )}
            </div>
            <div className="p-4">
              <div className="flex items-center gap-2">
                <MobileStatusPill tone="blue">{getProductTypeLabel(vehicle.product_type)}</MobileStatusPill>
                <span className="text-[12px] text-[#7a8394]">{vehicle.brand}</span>
              </div>
              <h2 className="mt-2 text-[20px] font-semibold text-[#253147]">{vehicle.model_name}</h2>
              {!isBattery ? (
                <p className="mt-1 text-[12px] text-[#667085]">
                  {[vehicle.vehicle_category, vehicle.vehicle_type, vehicle.battery_spec]
                    .filter(Boolean)
                    .join(" · ") || "未配置规格"}
                </p>
              ) : null}
            </div>
          </section>

          <section className="grid grid-cols-2 gap-2">
            <DetailMetric label="总库存" value={`${totalStock} ${stockUnit}`} emphasized />
            <DetailMetric label="零售价" value={salePrice == null ? "未填写" : `¥${formatPrice(salePrice)}`} />
            <DetailMetric label="批发价" value={wholesalePrice == null ? "未填写" : `¥${formatPrice(wholesalePrice)}`} />
            <DetailMetric
              label="成本"
              value={!showCost ? "按权限隐藏" : costPrice == null ? "未填写" : `¥${formatPrice(costPrice)}`}
            />
          </section>

          {!isBattery ? (
            <DetailSection title="规格信息">
              <InfoLine label="分类" value={[vehicle.vehicle_category, vehicle.vehicle_type].filter(Boolean).join(" · ") || "未配置"} />
              <InfoLine label="电机" value={vehicle.motor_power ? `${vehicle.motor_power}W` : "未配置"} />
              <InfoLine label="电池" value={vehicle.battery_spec || "未配置"} />
              <InfoLine label="库存预警" value={`${vehicle.stock_warning} ${stockUnit}`} />
            </DetailSection>
          ) : null}

          <DetailSection title="仓库分布">
            {(vehicle.warehouse_stocks ?? []).length > 0 ? (
              vehicle.warehouse_stocks?.map((stock) => (
                <InfoLine key={stock.warehouse_name} label={stock.warehouse_name} value={`${stock.quantity} ${stockUnit}`} />
              ))
            ) : (
              <EmptyLine text="暂无仓库分布数据" />
            )}
          </DetailSection>

          <DetailSection title="颜色 / SKU">
            {vehicle.skus.length > 0 ? (
              vehicle.skus.map((sku) => (
                <InfoLine key={sku.id} label={sku.color || "标准款"} value={`${sku.stock} ${stockUnit}`} />
              ))
            ) : (
              <EmptyLine text="暂无 SKU" />
            )}
          </DetailSection>

          {vehicle.product_type === "整车" ? (
            <DetailSection
              title="在库车架号"
              meta={
                unitsQuery.data
                  ? `已录入 ${unitsQuery.data.tracked_count} · 未录入 ${unitsQuery.data.untracked_count}`
                  : undefined
              }
            >
              {unitsQuery.isLoading ? (
                <div className="space-y-2 p-3">
                  <MobileSkeleton className="h-12" />
                  <MobileSkeleton className="h-12" />
                </div>
              ) : unitsQuery.isError ? (
                <EmptyLine text="车架号明细加载失败，请稍后重试" />
              ) : unitsQuery.data?.items.length ? (
                unitsQuery.data.items.map((unit) => (
                  <div key={`${unit.frame_number}-${unit.order_no}`} className="border-t border-[#edf0f4] px-4 py-3 first:border-t-0">
                    <div className="flex items-start justify-between gap-3">
                      <code className="break-all text-[12px] font-semibold text-[#344054]">{unit.frame_number}</code>
                      <MobileStatusPill tone={unit.status === "在库" ? "green" : "neutral"}>{unit.status}</MobileStatusPill>
                    </div>
                    <div className="mt-1.5 text-[11px] text-[#7a8394]">
                      {unit.sku_color || "标准款"} · {unit.warehouse_name || "未分配仓库"} · {unit.order_no}
                    </div>
                  </div>
                ))
              ) : (
                <EmptyLine text="当前没有已录入的在库车架号" />
              )}
            </DetailSection>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function DetailMetric({
  label,
  value,
  emphasized = false,
}: {
  label: string;
  value: string;
  emphasized?: boolean;
}) {
  return (
    <div className="rounded-[14px] border border-[#e4e8ef] bg-white p-3.5">
      <div className="text-[10px] text-[#7a8394]">{label}</div>
      <div className={`mt-1 text-[15px] font-semibold ${emphasized ? "text-[#244f8f]" : "text-[#344054]"}`}>
        {value}
      </div>
    </div>
  );
}

function DetailSection({
  title,
  meta,
  children,
}: {
  title: string;
  meta?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-[16px] border border-[#e4e8ef] bg-white">
      <div className="flex items-center justify-between border-b border-[#edf0f4] px-4 py-3">
        <h3 className="text-[14px] font-semibold text-[#344054]">{title}</h3>
        {meta ? <span className="text-[10px] text-[#7a8394]">{meta}</span> : null}
      </div>
      {children}
    </section>
  );
}

function InfoLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex min-h-11 items-center justify-between gap-3 border-t border-[#edf0f4] px-4 first:border-t-0">
      <span className="text-[12px] text-[#667085]">{label}</span>
      <span className="text-right text-[12px] font-medium text-[#344054]">{value}</span>
    </div>
  );
}

function EmptyLine({ text }: { text: string }) {
  return <div className="px-4 py-6 text-center text-[12px] text-[#8a93a3]">{text}</div>;
}
