"use client";

import { useEffect } from "react";
import { Loader2, Package, X } from "lucide-react";
import { useVehicleUnits, type Vehicle } from "@/features/catalog/inventory";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";

interface VehicleUnitsModalProps {
  vehicle: Vehicle | null;
  open: boolean;
  onClose: () => void;
}

export function VehicleUnitsModal({ vehicle, open, onClose }: VehicleUnitsModalProps) {
  const { data, isLoading } = useVehicleUnits(vehicle?.id ?? null, open);

  useEffect(() => {
    if (!open || !vehicle) return undefined;

    const frameNumbers = data?.items.map((item) => item.frame_number) ?? [];

    return setAssistantPageContextOverride({
      resource_type: "product",
      resource_id: vehicle.id,
      filters: {
        product_id: vehicle.id,
        vehicle_id: vehicle.id,
        product_name: vehicle.model_name,
        model_name: vehicle.model_name,
        vehicle_name: vehicle.model_name,
        brand: vehicle.brand,
        product_type: vehicle.product_type,
        frame_numbers: frameNumbers,
      },
    });
  }, [data?.items, open, vehicle]);

  if (!open || !vehicle) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6">
      <div
        className="absolute inset-0 backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={onClose}
      />
      <div
        className="card-editorial relative flex max-h-[88vh] w-full max-w-[1080px] flex-col overflow-hidden animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between px-6 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              {vehicle.brand} · {vehicle.model_name}
            </h3>
          </div>
          <button
            onClick={onClose}
            className="btn-ghost p-2"
            style={{ color: "var(--color-ink-muted)" }}
            aria-label="关闭"
          >
            <X size={16} />
          </button>
        </div>

        <div className="overflow-auto px-6 py-5">
          <div
            className="overflow-hidden"
            style={{
              borderRadius: "var(--radius-lg)",
              border: "1px solid var(--color-hairline)",
            }}
          >
            <div
              className="px-5 py-3 label-caps"
              style={{
                borderBottom: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-surface-muted)",
              }}
            >
              已录入车架号明细
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[780px] text-[13px] border-collapse">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)", backgroundColor: "var(--color-surface-muted)" }}>
                    <th className="label-caps px-5 py-3 text-left">车架号</th>
                    <th className="label-caps px-4 py-3 text-left">颜色</th>
                    <th className="label-caps px-4 py-3 text-left">入库单号</th>
                    <th className="label-caps px-4 py-3 text-left">供应商</th>
                    <th className="label-caps px-4 py-3 text-left">经办人</th>
                    <th className="label-caps px-4 py-3 text-left">仓库</th>
                    <th className="label-caps px-4 py-3 text-left">入库时间</th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-16 text-center" style={{ color: "var(--color-ink-faint)" }}>
                        <Loader2 size={18} className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : data?.items.length ? (
                    data.items.map((item) => (
                      <tr
                        key={`${item.order_id}-${item.frame_number}`}
                        className="transition-colors"
                        style={{ borderBottom: "1px solid var(--color-hairline)" }}
                        onMouseEnter={(e) => {
                          e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.backgroundColor = "transparent";
                        }}
                      >
                        <td className="px-5 py-3 font-mono" style={{ color: "var(--color-ink)" }}>
                          {item.frame_number}
                        </td>
                        <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
                          {item.sku_color || "—"}
                        </td>
                        <td className="px-4 py-3 font-mono" style={{ color: "var(--color-ink)" }}>
                          {item.order_no}
                        </td>
                        <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
                          {item.supplier_name || "—"}
                        </td>
                        <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
                          {item.handler_name || "—"}
                        </td>
                        <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
                          {item.warehouse_name || "—"}
                        </td>
                        <td className="px-4 py-3 font-mono tabular-nums" style={{ color: "var(--color-ink-faint)" }}>
                          {new Date(item.inbound_at).toLocaleString("zh-CN", {
                            year: "numeric",
                            month: "2-digit",
                            day: "2-digit",
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={7} className="px-4 py-16 text-center">
                        <div className="flex flex-col items-center gap-2" style={{ color: "var(--color-ink-faint)" }}>
                          <div
                            className="flex h-11 w-11 items-center justify-center"
                            style={{
                              borderRadius: "var(--radius-full)",
                              backgroundColor: "var(--color-surface-muted)",
                              border: "1px solid var(--color-hairline)",
                            }}
                          >
                            <Package size={18} />
                          </div>
                          <p className="text-[12px]">暂无可展开的车架号。</p>
                        </div>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
