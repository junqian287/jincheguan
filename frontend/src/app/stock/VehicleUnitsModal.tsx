"use client";

import { Loader2, Package, X } from "lucide-react";
import { useVehicleUnits } from "@/lib/hooks/useVehicles";
import type { Vehicle } from "@/types/vehicle";

interface VehicleUnitsModalProps {
  vehicle: Vehicle | null;
  open: boolean;
  onClose: () => void;
}

export function VehicleUnitsModal({ vehicle, open, onClose }: VehicleUnitsModalProps) {
  const { data, isLoading } = useVehicleUnits(vehicle?.id ?? null, open);

  if (!open || !vehicle) return null;

  const trackedCount = data?.tracked_count ?? 0;
  const untrackedCount = data?.untracked_count ?? 0;
  const currentStock = data?.current_stock ?? 0;
  const stockConsistencyStatus = data?.stock_consistency_status ?? "ok";
  const stockConsistencyNote = data?.stock_consistency_note ?? null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6">
      <div className="absolute inset-0 bg-black/35 backdrop-blur-sm" onClick={onClose} />
      <div className="relative flex max-h-[88vh] w-full max-w-[1080px] flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <div className="flex items-start justify-between border-b border-gray-100 px-6 py-4">
          <div>
            <h3 className="text-xl font-semibold text-gray-900">车辆明细</h3>
            <p className="mt-1 text-sm text-gray-500">
              {vehicle.brand} · {vehicle.model_name}
            </p>
          </div>
          <button
            onClick={onClose}
            className="flex h-9 w-9 items-center justify-center rounded-full text-gray-400 hover:bg-gray-100 hover:text-gray-600"
          >
            <X size={18} />
          </button>
        </div>

        <div className="overflow-auto px-6 py-5">
          <div className="grid grid-cols-3 gap-4">
            <SummaryCard label="当前库存" value={`${currentStock} 台`} tone="blue" />
            <SummaryCard label="已录车架号" value={`${trackedCount} 台`} tone="green" />
            <SummaryCard label="未录车架号" value={`${untrackedCount} 台`} tone="amber" />
          </div>

          {stockConsistencyStatus !== "ok" && stockConsistencyNote ? (
            <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
              {stockConsistencyNote}
            </div>
          ) : null}

          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            当前页按已确认入库单中的车架号展示单车信息。未录车架号的库存会计入“未录车架号”，但无法展开到单车级别。
          </div>

          <div className="mt-5 overflow-hidden rounded-2xl border border-gray-100">
            <div className="border-b border-gray-100 bg-gray-50 px-5 py-3 text-sm font-medium text-gray-700">
              已录入车架号明细
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[860px] text-sm">
                <thead>
                  <tr className="border-b border-gray-100 bg-gray-50/70 text-xs text-gray-500">
                    <th className="px-5 py-3 text-left font-medium">车架号</th>
                    <th className="px-4 py-3 text-left font-medium">颜色</th>
                    <th className="px-4 py-3 text-left font-medium">入库单号</th>
                    <th className="px-4 py-3 text-left font-medium">供应商</th>
                    <th className="px-4 py-3 text-left font-medium">经办人</th>
                    <th className="px-4 py-3 text-left font-medium">仓库</th>
                    <th className="px-4 py-3 text-left font-medium">入库时间</th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-16 text-center text-gray-400">
                        <Loader2 size={20} className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : data?.items.length ? (
                    data.items.map((item) => (
                      <tr key={`${item.order_id}-${item.frame_number}`} className="border-b border-gray-50 hover:bg-gray-50/50">
                        <td className="px-5 py-3 font-medium text-gray-900">{item.frame_number}</td>
                        <td className="px-4 py-3 text-gray-600">{item.sku_color || "—"}</td>
                        <td className="px-4 py-3 text-blue-700">{item.order_no}</td>
                        <td className="px-4 py-3 text-gray-600">{item.supplier_name || "—"}</td>
                        <td className="px-4 py-3 text-gray-600">{item.handler_name || "—"}</td>
                        <td className="px-4 py-3 text-gray-600">{item.warehouse_name || "—"}</td>
                        <td className="px-4 py-3 text-gray-500">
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
                      <td colSpan={7} className="px-4 py-16 text-center text-gray-400">
                        <div className="flex flex-col items-center gap-2">
                          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-gray-100 text-gray-400">
                            <Package size={20} />
                          </div>
                          <p className="text-sm font-medium text-gray-500">暂无单车级信息</p>
                          <p className="text-xs text-gray-400">该车型还没有录入过车架号，或当前库存都来自未记录车架号的入库单。</p>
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

function SummaryCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "blue" | "green" | "amber";
}) {
  const toneClass =
    tone === "blue"
      ? "bg-blue-50 text-blue-700"
      : tone === "green"
        ? "bg-green-50 text-green-700"
        : "bg-amber-50 text-amber-700";

  return (
    <div className="rounded-2xl border border-gray-100 bg-white px-5 py-4">
      <div className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${toneClass}`}>{label}</div>
      <div className="mt-3 text-2xl font-bold text-gray-900">{value}</div>
    </div>
  );
}
