"use client";

import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Check, Loader2, Search, X } from "lucide-react";
import { useBrands, useVehicles } from "@/features/catalog/inventory/hooks/useVehicles";
import type {
  Vehicle,
  VehicleCategory,
  VehicleType,
} from "@/features/catalog/inventory/types/vehicle";
import { cn } from "@/shared/lib/utils";

interface AccessoryVehiclePickerDialogProps {
  open: boolean;
  onClose: () => void;
  onSelect: (vehicle: Vehicle) => void;
  selectedBrand?: string;
  selectedModelName?: string;
  vehicleTypes: VehicleType[];
}

const ALL_OPTION = "全部";

export function AccessoryVehiclePickerDialog({
  open,
  onClose,
  onSelect,
  selectedBrand = "",
  selectedModelName = "",
  vehicleTypes,
}: AccessoryVehiclePickerDialogProps) {
  const [searchInput, setSearchInput] = useState("");
  const [brandFilter, setBrandFilter] = useState(ALL_OPTION);
  const [categoryFilter, setCategoryFilter] = useState<VehicleCategory | typeof ALL_OPTION>(
    ALL_OPTION
  );
  const [vehicleTypeFilter, setVehicleTypeFilter] = useState<VehicleType | typeof ALL_OPTION>(
    ALL_OPTION
  );
  const deferredSearchInput = useDeferredValue(searchInput);

  const { data: brands = [] } = useBrands("整车");

  useEffect(() => {
    if (!open) return;
    setSearchInput("");
    setCategoryFilter(ALL_OPTION);
    setVehicleTypeFilter(ALL_OPTION);
    setBrandFilter(selectedBrand.trim() || ALL_OPTION);
  }, [open, selectedBrand]);

  const queryFilters = useMemo(
    () => ({
      product_type: "整车" as const,
      brand: brandFilter === ALL_OPTION ? undefined : brandFilter,
      vehicle_category: categoryFilter === ALL_OPTION ? undefined : categoryFilter,
      vehicle_type:
        categoryFilter === "三轮车" && vehicleTypeFilter !== ALL_OPTION
          ? vehicleTypeFilter
          : undefined,
      status: "全部",
      stock_status: "全部",
      search: deferredSearchInput.trim(),
      limit: 200,
    }),
    [brandFilter, categoryFilter, deferredSearchInput, vehicleTypeFilter]
  );

  const { data, isLoading, isFetching } = useVehicles(queryFilters);
  const vehicles = data?.items ?? [];

  if (!open) return null;

  return createPortal(
    <div className="fixed inset-0 z-[110] flex items-center justify-center px-4 py-8">
      <div
        className="absolute inset-0 backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={onClose}
      />

      <div
        className="card-editorial relative flex max-h-[84vh] w-full max-w-4xl flex-col overflow-hidden animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between gap-4 px-6 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <p className="label-caps mb-1">Picker · 选车型</p>
            <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              选择所属车型
            </h3>
            <p className="mt-1 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
              选中后会同步带出车型名称；如果车型属于其他品牌，也会一并同步所属品牌。
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="btn-ghost p-2"
            style={{ color: "var(--color-ink-muted)" }}
            aria-label="关闭车型选择弹窗"
          >
            <X size={16} />
          </button>
        </div>

        <div
          className="space-y-4 px-6 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <label className="relative block">
            <Search
              size={14}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
              style={{ color: "var(--color-ink-faint)" }}
            />
            <input
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="搜索车型名称、品牌、车辆大类或车型分类"
              className="input-ink w-full pl-9"
            />
          </label>

          <div className="grid gap-3 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)]">
            <label className="space-y-1.5">
              <span className="label-caps block">品牌筛选</span>
              <select
                value={brandFilter}
                onChange={(event) => setBrandFilter(event.target.value)}
                className="input-ink w-full"
              >
                <option value={ALL_OPTION}>{ALL_OPTION}</option>
                {brands.map((brand) => (
                  <option key={brand} value={brand}>
                    {brand}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1.5">
              <span className="label-caps block">车辆大类</span>
              <select
                value={categoryFilter}
                onChange={(event) => {
                  const nextValue = event.target.value as VehicleCategory | typeof ALL_OPTION;
                  setCategoryFilter(nextValue);
                  if (nextValue !== "三轮车") {
                    setVehicleTypeFilter(ALL_OPTION);
                  }
                }}
                className="input-ink w-full"
              >
                <option value={ALL_OPTION}>{ALL_OPTION}</option>
                <option value="两轮车">两轮车</option>
                <option value="三轮车">三轮车</option>
              </select>
            </label>

            <label className="space-y-1.5">
              <span className="label-caps block">车型分类</span>
              <select
                value={vehicleTypeFilter}
                onChange={(event) => {
                  setVehicleTypeFilter(event.target.value as VehicleType | typeof ALL_OPTION);
                }}
                disabled={categoryFilter !== "三轮车"}
                className={cn(
                  "input-ink w-full",
                  categoryFilter !== "三轮车" && "cursor-not-allowed opacity-60"
                )}
              >
                <option value={ALL_OPTION}>{ALL_OPTION}</option>
                {vehicleTypes.map((vehicleType) => (
                  <option key={vehicleType} value={vehicleType}>
                    {vehicleType}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>

        <div className="flex-1 overflow-auto px-6 py-5">
          {isLoading ? (
            <PickerEmptyState
              icon={<Loader2 size={18} className="animate-spin" />}
              text="车型加载中..."
            />
          ) : vehicles.length > 0 ? (
            <div
              className="overflow-hidden"
              style={{
                borderRadius: "var(--radius-lg)",
                border: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-surface)",
              }}
            >
              <div className="overflow-auto">
                <table className="min-w-[760px] w-full border-collapse">
                  <thead
                    className="sticky top-0 z-10"
                    style={{ backgroundColor: "var(--color-surface-muted)" }}
                  >
                    <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                      <th className={headerCellCls}>车型名称</th>
                      <th className={headerCellCls}>品牌</th>
                      <th className={headerCellCls}>车辆大类</th>
                      <th className={headerCellCls}>车型分类</th>
                      <th className={headerCellCls}>状态</th>
                      <th className={cn(headerCellCls, "text-right")}>操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {vehicles.map((vehicle) => {
                      const isSelected =
                        vehicle.brand === selectedBrand &&
                        vehicle.model_name === selectedModelName;

                      return (
                        <tr
                          key={vehicle.id}
                          className="transition-colors"
                          style={{
                            borderBottom: "1px solid var(--color-hairline)",
                            backgroundColor: isSelected ? "var(--color-accent-wash)" : "transparent",
                          }}
                          onMouseEnter={(e) => {
                            if (!isSelected) {
                              e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                            }
                          }}
                          onMouseLeave={(e) => {
                            if (!isSelected) {
                              e.currentTarget.style.backgroundColor = "transparent";
                            }
                          }}
                        >
                          <td className={bodyCellCls}>
                            <div style={{ color: "var(--color-ink)" }}>{vehicle.model_name}</div>
                          </td>
                          <td className={bodyCellCls}>{vehicle.brand}</td>
                          <td className={bodyCellCls}>
                            {vehicle.vehicle_category ?? "—"}
                          </td>
                          <td className={bodyCellCls}>
                            {vehicle.vehicle_type ?? "—"}
                          </td>
                          <td className={bodyCellCls}>
                            <StatusBadge status={vehicle.status} />
                          </td>
                          <td className={cn(bodyCellCls, "text-right")}>
                            <button
                              type="button"
                              onClick={() => {
                                onSelect(vehicle);
                                onClose();
                              }}
                              className={cn(
                                "inline-flex h-7 items-center gap-1.5 px-2.5 text-[11.5px] transition-colors",
                                isSelected ? "btn-ink" : "btn-outline"
                              )}
                            >
                              {isSelected ? <Check size={12} /> : null}
                              {isSelected ? "已选" : "选择"}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <PickerEmptyState
              text={isFetching ? "车型加载中..." : "没有匹配的车型"}
            />
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}

function StatusBadge({ status }: { status: Vehicle["status"] }) {
  return (
    <span className={status === "在售" ? "pill pill-success" : "pill"}>
      <span
        className="inline-block h-1.5 w-1.5 rounded-full"
        style={{ backgroundColor: status === "在售" ? "var(--color-success)" : "var(--color-ink-faint)" }}
      />
      {status}
    </span>
  );
}

function PickerEmptyState({
  text,
  icon,
}: {
  text: string;
  icon?: React.ReactNode;
}) {
  return (
    <div
      className="flex min-h-[280px] flex-col items-center justify-center gap-3 text-[13px]"
      style={{
        borderRadius: "var(--radius-lg)",
        border: "1px dashed var(--color-hairline)",
        backgroundColor: "var(--color-surface-muted)",
        color: "var(--color-ink-faint)",
      }}
    >
      {icon ?? (
        <div
          className="flex h-10 w-10 items-center justify-center"
          style={{
            borderRadius: "var(--radius-full)",
            backgroundColor: "var(--color-surface)",
            border: "1px solid var(--color-hairline)",
            color: "var(--color-ink-faint)",
          }}
        >
          <Search size={16} />
        </div>
      )}
      <span>{text}</span>
    </div>
  );
}

const headerCellCls =
  "label-caps px-4 py-3 text-left whitespace-nowrap";

const bodyCellCls =
  "px-4 py-3 text-[13px] align-middle";
