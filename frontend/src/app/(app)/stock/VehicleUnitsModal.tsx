"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowRightLeft, Loader2, Package, X } from "lucide-react";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import { useWarehouses } from "@/lib/hooks/useWarehouses";
import { useStocktakeVehicleSku, useTransferVehicleUnits, useVehicleUnits } from "@/lib/hooks/useVehicles";
import type { Vehicle } from "@/types/vehicle";

interface VehicleUnitsModalProps {
  vehicle: Vehicle | null;
  open: boolean;
  onClose: () => void;
}

export function VehicleUnitsModal({ vehicle, open, onClose }: VehicleUnitsModalProps) {
  const { data, isLoading } = useVehicleUnits(vehicle?.id ?? null, open);
  const { data: warehouseData } = useWarehouses(undefined, open);
  const transferMutation = useTransferVehicleUnits(vehicle?.id ?? null);
  const stocktakeMutation = useStocktakeVehicleSku(vehicle?.id ?? null);
  const [selectedTransferFrameNumbers, setSelectedTransferFrameNumbers] = useState<string[]>([]);
  const [targetWarehouseName, setTargetWarehouseName] = useState("");
  const [stocktakeSkuId, setStocktakeSkuId] = useState("");
  const [actualQuantity, setActualQuantity] = useState("");
  const [selectedStocktakeFrameNumbers, setSelectedStocktakeFrameNumbers] = useState<string[]>([]);
  const [stocktakeRemark, setStocktakeRemark] = useState("");

  const enabledWarehouseOptions = useMemo(
    () =>
      (warehouseData?.items ?? [])
        .filter((item) => item.status === "启用")
        .map((item) => ({ value: item.name, label: item.name })),
    [warehouseData?.items]
  );

  useEffect(() => {
    if (!open) return;
    setSelectedTransferFrameNumbers([]);
    setSelectedStocktakeFrameNumbers([]);
    setStocktakeRemark("");
  }, [open, vehicle?.id]);

  useEffect(() => {
    if (!open || enabledWarehouseOptions.length === 0) return;
    setTargetWarehouseName((current) => current || enabledWarehouseOptions[0]?.value || "");
  }, [enabledWarehouseOptions, open]);

  const skuSummaries = useMemo(() => {
    const skus = vehicle?.skus ?? [];
    const trackedCountBySku: Record<string, number> = {};
    const frameNumbersBySku: Record<string, string[]> = {};
    for (const item of data?.items ?? []) {
      trackedCountBySku[item.sku_id] = (trackedCountBySku[item.sku_id] ?? 0) + 1;
      frameNumbersBySku[item.sku_id] = [...(frameNumbersBySku[item.sku_id] ?? []), item.frame_number];
    }

    return skus.map((sku) => {
      const trackedCount = trackedCountBySku[sku.id] ?? 0;
      const currentStock = sku.stock ?? 0;
      return {
        sku_id: sku.id,
        label: sku.color || "默认颜色",
        current_stock: currentStock,
        tracked_count: trackedCount,
        untracked_count: Math.max(currentStock - trackedCount, 0),
        frame_numbers: frameNumbersBySku[sku.id] ?? [],
      };
    });
  }, [data?.items, vehicle?.skus]);

  const stocktakeSkuOptions = useMemo(
    () => skuSummaries.map((item) => ({ value: item.sku_id, label: item.label })),
    [skuSummaries]
  );

  useEffect(() => {
    if (!open || skuSummaries.length === 0) return;
    setStocktakeSkuId((current) =>
      current && skuSummaries.some((item) => item.sku_id === current) ? current : skuSummaries[0].sku_id
    );
  }, [open, skuSummaries]);

  const activeStocktakeSku = useMemo(
    () => skuSummaries.find((item) => item.sku_id === stocktakeSkuId) ?? null,
    [skuSummaries, stocktakeSkuId]
  );

  useEffect(() => {
    if (!open || !activeStocktakeSku) return;
    setActualQuantity(String(activeStocktakeSku.current_stock));
    setSelectedStocktakeFrameNumbers([]);
    setStocktakeRemark("");
  }, [activeStocktakeSku, open]);

  const trackedCount = data?.tracked_count ?? 0;
  const untrackedCount = data?.untracked_count ?? 0;
  const currentStock = data?.current_stock ?? 0;
  const stockConsistencyStatus = data?.stock_consistency_status ?? "ok";
  const stockConsistencyNote = data?.stock_consistency_note ?? null;
  const frameNumbers = data?.items.map((item) => item.frame_number) ?? [];
  const allSelected = frameNumbers.length > 0 && frameNumbers.every((item) => selectedTransferFrameNumbers.includes(item));
  const parsedActualQuantity = Number(actualQuantity);
  const hasValidActualQuantity = Number.isInteger(parsedActualQuantity) && parsedActualQuantity >= 0;
  const shortage = activeStocktakeSku && hasValidActualQuantity
    ? Math.max(activeStocktakeSku.current_stock - parsedActualQuantity, 0)
    : 0;
  const requiredTrackedRemovalCount = activeStocktakeSku
    ? Math.max(shortage - activeStocktakeSku.untracked_count, 0)
    : 0;

  if (!open || !vehicle) return null;

  async function handleTransfer() {
    if (!vehicle || selectedTransferFrameNumbers.length === 0 || !targetWarehouseName) return;
    await transferMutation.mutateAsync({
      frame_numbers: selectedTransferFrameNumbers,
      target_warehouse_name: targetWarehouseName,
    });
    setSelectedTransferFrameNumbers([]);
  }

  function toggleFrameNumber(frameNumber: string) {
    setSelectedTransferFrameNumbers((prev) =>
      prev.includes(frameNumber) ? prev.filter((item) => item !== frameNumber) : [...prev, frameNumber]
    );
  }

  function toggleStocktakeFrameNumber(frameNumber: string) {
    setSelectedStocktakeFrameNumbers((prev) =>
      prev.includes(frameNumber) ? prev.filter((item) => item !== frameNumber) : [...prev, frameNumber]
    );
  }

  async function handleStocktake() {
    if (!vehicle || !activeStocktakeSku || !hasValidActualQuantity) return;
    await stocktakeMutation.mutateAsync({
      sku_id: activeStocktakeSku.sku_id,
      actual_quantity: parsedActualQuantity,
      frame_numbers: selectedStocktakeFrameNumbers,
      remark: stocktakeRemark.trim() || undefined,
    });
  }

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

          <div className="mt-4 rounded-2xl border border-blue-100 bg-blue-50/70 px-4 py-4">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <div className="text-sm font-semibold text-gray-900">批量调拨</div>
                <div className="mt-1 text-xs text-gray-500">
                  选中车架号后可直接调拨到目标仓库，库存数量不会变化，只更新所属仓库。
                </div>
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <div className="min-w-[220px]">
                  <div className="mb-1 text-xs font-medium text-gray-500">目标仓库</div>
                  <PortalDropdown
                    value={targetWarehouseName}
                    onChange={setTargetWarehouseName}
                    options={enabledWarehouseOptions}
                    placeholder="选择目标仓库"
                    className="h-11 w-full rounded-xl"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void handleTransfer()}
                  disabled={selectedTransferFrameNumbers.length === 0 || !targetWarehouseName || transferMutation.isPending}
                  className="inline-flex h-11 items-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {transferMutation.isPending ? <Loader2 size={16} className="animate-spin" /> : <ArrowRightLeft size={16} />}
                  调拨已选 {selectedTransferFrameNumbers.length} 台
                </button>
              </div>
            </div>
          </div>

          <div className="mt-4 rounded-2xl border border-emerald-100 bg-emerald-50/70 px-4 py-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="text-sm font-semibold text-gray-900">库存盘点</div>
                <div className="mt-1 text-xs text-gray-500">
                  盘盈会补到未录车架号库存；盘亏会先冲减未录车架号库存，不够时必须选中对应车架号。
                </div>
              </div>
            </div>

            <div className="mt-4 grid gap-3 md:grid-cols-[220px_140px_1fr]">
              <div>
                <div className="mb-1 text-xs font-medium text-gray-500">颜色款式</div>
                <PortalDropdown
                  value={stocktakeSkuId}
                  onChange={setStocktakeSkuId}
                  options={stocktakeSkuOptions}
                  placeholder="选择颜色"
                  className="h-11 w-full rounded-xl"
                />
              </div>
              <div>
                <div className="mb-1 text-xs font-medium text-gray-500">实际库存</div>
                <input
                  type="number"
                  min={0}
                  step={1}
                  value={actualQuantity}
                  onChange={(e) => setActualQuantity(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 bg-white px-3 text-sm"
                />
              </div>
              <div>
                <div className="mb-1 text-xs font-medium text-gray-500">备注</div>
                <input
                  value={stocktakeRemark}
                  onChange={(e) => setStocktakeRemark(e.target.value)}
                  placeholder="本次盘点说明，可选"
                  className="h-11 w-full rounded-xl border border-gray-200 bg-white px-3 text-sm"
                />
              </div>
            </div>

            {activeStocktakeSku ? (
              <div className="mt-3 grid gap-3 md:grid-cols-3">
                <MiniSummary label="系统库存" value={`${activeStocktakeSku.current_stock} 台`} />
                <MiniSummary label="已录车架号" value={`${activeStocktakeSku.tracked_count} 台`} />
                <MiniSummary label="未录车架号" value={`${activeStocktakeSku.untracked_count} 台`} />
              </div>
            ) : null}

            {activeStocktakeSku && requiredTrackedRemovalCount > 0 ? (
              <div className="mt-4 rounded-xl border border-amber-200 bg-white px-4 py-4">
                <div className="text-sm font-medium text-gray-900">
                  还需选择 {requiredTrackedRemovalCount} 台已录车架号车辆作为盘亏
                </div>
                <div className="mt-1 text-xs text-gray-500">
                  本次盘亏 {shortage} 台，其中 {activeStocktakeSku.untracked_count} 台会先冲减未录车架号库存。
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {activeStocktakeSku.frame_numbers.map((frameNumber) => (
                    <label
                      key={frameNumber}
                      className={`inline-flex cursor-pointer items-center gap-2 rounded-full border px-3 py-2 text-xs transition ${
                        selectedStocktakeFrameNumbers.includes(frameNumber)
                          ? "border-amber-300 bg-amber-50 text-amber-700"
                          : "border-gray-200 bg-white text-gray-600"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={selectedStocktakeFrameNumbers.includes(frameNumber)}
                        onChange={() => toggleStocktakeFrameNumber(frameNumber)}
                        className="h-3.5 w-3.5 rounded border-gray-300"
                      />
                      {frameNumber}
                    </label>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="mt-4 flex justify-end">
              <button
                type="button"
                onClick={() => void handleStocktake()}
                disabled={
                  !activeStocktakeSku ||
                  !hasValidActualQuantity ||
                  parsedActualQuantity === activeStocktakeSku.current_stock ||
                  selectedStocktakeFrameNumbers.length !== requiredTrackedRemovalCount ||
                  stocktakeMutation.isPending
                }
                className="inline-flex h-11 items-center gap-2 rounded-xl bg-emerald-600 px-4 text-sm font-medium text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {stocktakeMutation.isPending ? <Loader2 size={16} className="animate-spin" /> : null}
                确认盘点
              </button>
            </div>
          </div>

          <div className="mt-5 overflow-hidden rounded-2xl border border-gray-100">
            <div className="border-b border-gray-100 bg-gray-50 px-5 py-3 text-sm font-medium text-gray-700">
              已录入车架号明细
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[860px] text-sm">
                <thead>
                  <tr className="border-b border-gray-100 bg-gray-50/70 text-xs text-gray-500">
                    <th className="px-4 py-3 text-center font-medium">
                      <input
                        type="checkbox"
                        checked={allSelected}
                        onChange={(e) => setSelectedTransferFrameNumbers(e.target.checked ? frameNumbers : [])}
                        className="h-4 w-4 rounded border-gray-300"
                      />
                    </th>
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
                      <td colSpan={8} className="px-4 py-16 text-center text-gray-400">
                        <Loader2 size={20} className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : data?.items.length ? (
                    data.items.map((item) => (
                      <tr key={`${item.order_id}-${item.frame_number}`} className="border-b border-gray-50 hover:bg-gray-50/50">
                        <td className="px-4 py-3 text-center">
                          <input
                            type="checkbox"
                            checked={selectedTransferFrameNumbers.includes(item.frame_number)}
                            onChange={() => toggleFrameNumber(item.frame_number)}
                            className="h-4 w-4 rounded border-gray-300"
                          />
                        </td>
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
                      <td colSpan={8} className="px-4 py-16 text-center text-gray-400">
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

function MiniSummary({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-emerald-100 bg-white px-4 py-3">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="mt-2 text-lg font-semibold text-gray-900">{value}</div>
    </div>
  );
}
