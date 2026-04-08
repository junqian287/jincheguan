"use client";

import { useState } from "react";
import { Loader2, Plus, Minus, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { useAdjustStock } from "@/lib/hooks/useVehicles";
import type { Vehicle, VehicleSKU } from "@/types/vehicle";

interface StockAdjustModalProps {
  vehicle: Vehicle;
  sku: VehicleSKU;
  onClose: () => void;
}

export function StockAdjustModal({ vehicle, sku, onClose }: StockAdjustModalProps) {
  const [mode, setMode] = useState<"in" | "out">("in");
  const [amount, setAmount] = useState("");
  const adjustMutation = useAdjustStock();

  const delta = mode === "in" ? Number(amount) : -Number(amount);
  const newStock = sku.stock + (Number(amount) ? delta : 0);
  const isValid = Number(amount) > 0 && newStock >= 0;

  function handleSubmit() {
    if (!isValid) return;
    adjustMutation.mutate(
      { skuId: sku.id, delta },
      { onSuccess: () => onClose() }
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-white rounded-2xl shadow-2xl w-[400px] p-6 flex flex-col gap-5">
        {/* 头部 */}
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold text-gray-900">调整库存</h3>
            <p className="text-xs text-gray-400 mt-0.5">
              {vehicle.model_name}
              {sku.color ? ` · ${sku.color}` : ""}
            </p>
          </div>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full hover:bg-gray-100 flex items-center justify-center text-gray-400"
          >
            <X size={16} />
          </button>
        </div>

        {/* 当前库存 */}
        <div className="bg-gray-50 rounded-xl p-4 flex items-center justify-between">
          <span className="text-sm text-gray-500">当前库存</span>
          <span className="text-2xl font-bold text-gray-900">{sku.stock}</span>
        </div>

        {/* 入库 / 出库 切换 */}
        <div className="flex h-10 rounded-lg border border-gray-200 overflow-hidden">
          <button
            type="button"
            onClick={() => setMode("in")}
            className={cn(
              "flex-1 flex items-center justify-center gap-1.5 text-sm font-medium transition-all",
              mode === "in"
                ? "bg-green-600 text-white"
                : "bg-white text-gray-500 hover:bg-gray-50"
            )}
          >
            <Plus size={14} />
            入库
          </button>
          <button
            type="button"
            onClick={() => setMode("out")}
            className={cn(
              "flex-1 flex items-center justify-center gap-1.5 text-sm font-medium transition-all border-l border-gray-200",
              mode === "out"
                ? "bg-orange-500 text-white"
                : "bg-white text-gray-500 hover:bg-gray-50"
            )}
          >
            <Minus size={14} />
            出库
          </button>
        </div>

        {/* 数量输入 */}
        <div>
          <label className="block text-xs text-gray-500 mb-1.5">
            {mode === "in" ? "入库" : "出库"}数量
          </label>
          <input
            type="text"
            inputMode="numeric"
            value={amount}
            onChange={(e) => {
              const v = e.target.value.replace(/\D/g, "");
              setAmount(v);
            }}
            placeholder="请输入数量"
            className="w-full px-4 py-3 text-lg font-medium text-center border border-gray-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400"
          />
          {Number(amount) > 0 && newStock < 0 && (
            <p className="text-xs text-red-500 mt-1.5">出库数量不能超过当前库存</p>
          )}
        </div>

        {/* 调整后预览 */}
        {Number(amount) > 0 && newStock >= 0 && (
          <div className="flex items-center justify-between bg-blue-50 rounded-xl p-4">
            <span className="text-sm text-blue-600">调整后库存</span>
            <span className="text-2xl font-bold text-blue-700">{newStock}</span>
          </div>
        )}

        {/* 操作按钮 */}
        <div className="flex gap-3">
          <button
            onClick={onClose}
            className="flex-1 py-2.5 text-sm font-medium text-gray-700 border border-gray-200 rounded-xl hover:bg-gray-50 transition-colors"
          >
            取消
          </button>
          <button
            onClick={handleSubmit}
            disabled={!isValid || adjustMutation.isPending}
            className={cn(
              "flex-1 py-2.5 text-sm font-medium text-white rounded-xl transition-colors",
              mode === "in" ? "bg-green-600 hover:bg-green-700" : "bg-orange-500 hover:bg-orange-600",
              (!isValid || adjustMutation.isPending) && "opacity-50 cursor-not-allowed"
            )}
          >
            {adjustMutation.isPending ? (
              <span className="flex items-center justify-center gap-2">
                <Loader2 size={14} className="animate-spin" />
                处理中...
              </span>
            ) : "确认调整"}
          </button>
        </div>
      </div>
    </div>
  );
}
