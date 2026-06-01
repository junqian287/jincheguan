"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowRightLeft, Loader2, Package, X } from "lucide-react";
import { useStocktakeVehicleSku, useTransferVehicleUnits, useVehicleUnits, type Vehicle } from "@/features/catalog/inventory";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { useWarehouses } from "@/features/inventory/warehouses";
import { PortalDropdown } from "@/shared/ui";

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

  useEffect(() => {
    if (!open || !vehicle) return undefined;

    const selectedFrameNumbers = Array.from(
      new Set([...selectedTransferFrameNumbers, ...selectedStocktakeFrameNumbers])
    );

    return setAssistantPageContextOverride({
      resource_type: selectedFrameNumbers.length > 0 ? "vehicle_unit" : "product",
      resource_id: selectedFrameNumbers.length === 1 ? selectedFrameNumbers[0] : vehicle.id,
      filters: {
        product_id: vehicle.id,
        vehicle_id: vehicle.id,
        product_name: vehicle.model_name,
        model_name: vehicle.model_name,
        vehicle_name: vehicle.model_name,
        brand: vehicle.brand,
        product_type: vehicle.product_type,
        frame_numbers: selectedFrameNumbers,
        selected_transfer_frame_numbers: selectedTransferFrameNumbers,
        selected_stocktake_frame_numbers: selectedStocktakeFrameNumbers,
        stocktake_color: activeStocktakeSku?.label ?? null,
      },
    });
  }, [activeStocktakeSku?.label, open, selectedStocktakeFrameNumbers, selectedTransferFrameNumbers, vehicle]);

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
          <div className="grid grid-cols-3 gap-4">
            <SummaryCard label="当前库存" value={currentStock} tone="ink" />
            <SummaryCard label="已录车架号" value={trackedCount} tone="success" />
            <SummaryCard label="未录车架号" value={untrackedCount} tone="warning" />
          </div>

          {stockConsistencyStatus !== "ok" && stockConsistencyNote ? (
            <div
              className="mt-4 px-4 py-3 text-[12.5px]"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px solid var(--color-danger)",
                backgroundColor: "var(--color-danger-wash)",
                color: "var(--color-danger)",
              }}
            >
              {stockConsistencyNote}
            </div>
          ) : null}

          <div
            className="mt-4 px-4 py-3 text-[12.5px]"
            style={{
              borderRadius: "var(--radius-md)",
              border: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface-muted)",
              color: "var(--color-ink-muted)",
            }}
          >
            未录车架号的库存只计数，不能展开到单车。
          </div>

          {/* 批量调拨 */}
          <div
            className="mt-4 px-5 py-4"
            style={{
              borderRadius: "var(--radius-lg)",
              border: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface)",
            }}
          >
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <div className="font-display text-[16px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                  批量调拨
                </div>
                <div className="mt-1 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                  调拨只更新所属仓库。
                </div>
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <div className="min-w-[220px]">
                  <div className="label-caps mb-1.5">目标仓库</div>
                  <PortalDropdown
                    value={targetWarehouseName}
                    onChange={setTargetWarehouseName}
                    options={enabledWarehouseOptions}
                    placeholder="选择目标仓库"
                    className="input-ink w-full"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void handleTransfer()}
                  disabled={selectedTransferFrameNumbers.length === 0 || !targetWarehouseName || transferMutation.isPending}
                  className="btn-ink disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {transferMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <ArrowRightLeft size={14} />}
                  调拨已选 {selectedTransferFrameNumbers.length} 台
                </button>
              </div>
            </div>
          </div>

          {/* 库存盘点 */}
          <div
            className="mt-4 px-5 py-4"
            style={{
              borderRadius: "var(--radius-lg)",
              border: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface)",
            }}
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="font-display text-[16px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                  库存盘点
                </div>
                <div className="mt-1 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                  盘亏不足时需选择车架号。
                </div>
              </div>
            </div>

            <div className="mt-4 grid gap-3 md:grid-cols-[220px_140px_1fr]">
              <div>
                <div className="label-caps mb-1.5">颜色款式</div>
                <PortalDropdown
                  value={stocktakeSkuId}
                  onChange={setStocktakeSkuId}
                  options={stocktakeSkuOptions}
                  placeholder="选择颜色"
                  className="input-ink w-full"
                />
              </div>
              <div>
                <div className="label-caps mb-1.5">实际库存</div>
                <input
                  type="number"
                  min={0}
                  step={1}
                  value={actualQuantity}
                  onChange={(e) => setActualQuantity(e.target.value)}
                  className="input-ink w-full font-mono tabular-nums"
                />
              </div>
              <div>
                <div className="label-caps mb-1.5">备注</div>
                <input
                  value={stocktakeRemark}
                  onChange={(e) => setStocktakeRemark(e.target.value)}
                  placeholder="本次盘点说明，可选"
                  className="input-ink w-full"
                />
              </div>
            </div>

            {activeStocktakeSku ? (
              <div className="mt-3 grid gap-3 md:grid-cols-3">
                <MiniSummary label="系统库存" value={activeStocktakeSku.current_stock} />
                <MiniSummary label="已录车架号" value={activeStocktakeSku.tracked_count} />
                <MiniSummary label="未录车架号" value={activeStocktakeSku.untracked_count} />
              </div>
            ) : null}

            {activeStocktakeSku && requiredTrackedRemovalCount > 0 ? (
              <div
                className="mt-4 px-4 py-4"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-warning)",
                  backgroundColor: "var(--color-warning-wash)",
                }}
              >
                <div className="text-[13px]" style={{ color: "var(--color-ink)" }}>
                  还需选择 {requiredTrackedRemovalCount} 台已录车架号车辆作为盘亏
                </div>
                <div className="mt-1 text-[11.5px]" style={{ color: "var(--color-ink-muted)" }}>
                  本次盘亏 {shortage} 台，其中 {activeStocktakeSku.untracked_count} 台会先冲减未录车架号库存。
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {activeStocktakeSku.frame_numbers.map((frameNumber) => {
                    const checked = selectedStocktakeFrameNumbers.includes(frameNumber);
                    return (
                      <label
                        key={frameNumber}
                        className="inline-flex cursor-pointer items-center gap-2 px-3 py-1.5 text-[12px] font-mono transition-colors"
                        style={{
                          borderRadius: "var(--radius-full)",
                          border: `1px solid ${checked ? "var(--color-ink)" : "var(--color-hairline)"}`,
                          backgroundColor: checked ? "var(--color-ink)" : "var(--color-surface)",
                          color: checked ? "var(--color-canvas)" : "var(--color-ink-muted)",
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleStocktakeFrameNumber(frameNumber)}
                          className="h-3 w-3"
                        />
                        {frameNumber}
                      </label>
                    );
                  })}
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
                className="btn-ink disabled:cursor-not-allowed disabled:opacity-60"
              >
                {stocktakeMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
                确认盘点
              </button>
            </div>
          </div>

          {/* 已录入车架号明细 */}
          <div
            className="mt-5 overflow-hidden"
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
              <table className="w-full min-w-[860px] text-[13px] border-collapse">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)", backgroundColor: "var(--color-surface-muted)" }}>
                    <th className="label-caps px-4 py-3 text-center">
                      <input
                        type="checkbox"
                        checked={allSelected}
                        onChange={(e) => setSelectedTransferFrameNumbers(e.target.checked ? frameNumbers : [])}
                        className="h-3.5 w-3.5"
                      />
                    </th>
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
                      <td colSpan={8} className="px-4 py-16 text-center" style={{ color: "var(--color-ink-faint)" }}>
                        <Loader2 size={18} className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : data?.items.length ? (
                    data.items.map((item) => {
                      const isSelected = selectedTransferFrameNumbers.includes(item.frame_number);
                      return (
                        <tr
                          key={`${item.order_id}-${item.frame_number}`}
                          className="transition-colors"
                          style={{
                            borderBottom: "1px solid var(--color-hairline)",
                            backgroundColor: isSelected ? "var(--color-surface-muted)" : "transparent",
                          }}
                          onMouseEnter={(e) => {
                            if (!isSelected) e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                          }}
                          onMouseLeave={(e) => {
                            if (!isSelected) e.currentTarget.style.backgroundColor = "transparent";
                          }}
                        >
                          <td className="px-4 py-3 text-center">
                            <input
                              type="checkbox"
                              checked={isSelected}
                              onChange={() => toggleFrameNumber(item.frame_number)}
                              className="h-3.5 w-3.5"
                            />
                          </td>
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
                      );
                    })
                  ) : (
                    <tr>
                      <td colSpan={8} className="px-4 py-16 text-center">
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

function SummaryCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: "ink" | "success" | "warning";
}) {
  const toneColor =
    tone === "success"
      ? "var(--color-success)"
      : tone === "warning"
        ? "var(--color-warning)"
        : "var(--color-ink)";
  const toneWash =
    tone === "success"
      ? "var(--color-success-wash)"
      : tone === "warning"
        ? "var(--color-warning-wash)"
        : "var(--color-ink-wash)";

  return (
    <div
      className="px-5 py-4"
      style={{
        borderRadius: "var(--radius-lg)",
        border: "1px solid var(--color-hairline)",
        backgroundColor: "var(--color-surface)",
      }}
    >
      <div className="flex items-center gap-1.5">
        <span
          className="inline-block h-1.5 w-1.5 rounded-full"
          style={{ backgroundColor: toneColor }}
        />
        <p className="label-caps">{label}</p>
      </div>
      <div
        className="mt-2 font-display tracking-tight tabular-nums"
        style={{ fontSize: "28px", color: "var(--color-ink)", backgroundColor: toneWash === "var(--color-ink-wash)" ? "transparent" : "transparent" }}
      >
        <span className="tabular-nums">{value}</span>
        <span className="ml-1 text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
          台
        </span>
      </div>
    </div>
  );
}

function MiniSummary({ label, value }: { label: string; value: number }) {
  return (
    <div
      className="px-4 py-3"
      style={{
        borderRadius: "var(--radius-md)",
        border: "1px solid var(--color-hairline)",
        backgroundColor: "var(--color-surface-muted)",
      }}
    >
      <div className="label-caps">{label}</div>
      <div className="mt-1.5 font-display tabular-nums" style={{ fontSize: "18px", color: "var(--color-ink)" }}>
        {value}
        <span className="ml-1 text-[11.5px]" style={{ color: "var(--color-ink-faint)" }}>
          台
        </span>
      </div>
    </div>
  );
}
