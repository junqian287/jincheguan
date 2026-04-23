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
        className="absolute inset-0 bg-black/40 backdrop-blur-sm"
        onClick={onClose}
      />

      <div className="relative flex max-h-[80vh] w-full max-w-4xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
        <div className="flex items-start justify-between gap-4 border-b border-gray-100 px-6 py-5">
          <div>
            <h3 className="text-lg font-semibold text-gray-900">选择所属车型</h3>
            <p className="mt-1 text-sm text-gray-500">
              选中后会同步带出车型名称；如果车型属于其他品牌，也会一并同步所属品牌。
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-9 w-9 items-center justify-center rounded-full text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
            aria-label="关闭车型选择弹窗"
          >
            <X size={16} />
          </button>
        </div>

        <div className="space-y-4 border-b border-gray-100 px-6 py-5">
          <label className="relative block">
            <Search
              size={15}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"
            />
            <input
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="搜索车型名称、品牌、车辆大类或车型分类"
              className="w-full rounded-xl border border-gray-200 bg-white py-2.5 pl-9 pr-3 text-sm transition-colors focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
          </label>

          <div className="grid gap-3 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)]">
            <label className="space-y-1.5">
              <span className="block text-xs text-gray-500">品牌筛选</span>
              <select
                value={brandFilter}
                onChange={(event) => setBrandFilter(event.target.value)}
                className={selectCls}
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
              <span className="block text-xs text-gray-500">车辆大类</span>
              <select
                value={categoryFilter}
                onChange={(event) => {
                  const nextValue = event.target.value as VehicleCategory | typeof ALL_OPTION;
                  setCategoryFilter(nextValue);
                  if (nextValue !== "三轮车") {
                    setVehicleTypeFilter(ALL_OPTION);
                  }
                }}
                className={selectCls}
              >
                <option value={ALL_OPTION}>{ALL_OPTION}</option>
                <option value="两轮车">两轮车</option>
                <option value="三轮车">三轮车</option>
              </select>
            </label>

            <label className="space-y-1.5">
              <span className="block text-xs text-gray-500">车型分类</span>
              <select
                value={vehicleTypeFilter}
                onChange={(event) => {
                  setVehicleTypeFilter(event.target.value as VehicleType | typeof ALL_OPTION);
                }}
                disabled={categoryFilter !== "三轮车"}
                className={cn(selectCls, categoryFilter !== "三轮车" && "cursor-not-allowed bg-gray-50 text-gray-400")}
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
            <div className="overflow-hidden rounded-2xl border border-gray-200 bg-white">
              <div className="overflow-auto">
                <table className="min-w-[760px] w-full border-collapse">
                  <thead className="sticky top-0 z-10 bg-gray-50/95 backdrop-blur">
                    <tr className="border-b border-gray-200">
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
                          className={cn(
                            "border-b border-gray-100 transition-colors last:border-b-0 hover:bg-gray-50",
                            isSelected && "bg-blue-50/80 hover:bg-blue-50"
                          )}
                        >
                          <td className={bodyCellCls}>
                            <div className="font-medium text-gray-900">
                              {vehicle.model_name}
                            </div>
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
                                "inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-medium transition-colors",
                                isSelected
                                  ? "bg-blue-600 text-white"
                                  : "border border-gray-200 bg-white text-gray-700 hover:border-blue-200 hover:text-blue-600"
                              )}
                            >
                              {isSelected ? <Check size={13} /> : null}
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
    <span
      className={cn(
        "inline-flex rounded-full px-2.5 py-1 text-xs font-medium",
        status === "在售"
          ? "bg-emerald-50 text-emerald-700"
          : "bg-gray-100 text-gray-500"
      )}
    >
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
    <div className="flex min-h-[280px] flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-gray-200 bg-gray-50/70 text-sm text-gray-400">
      {icon ?? (
        <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white text-gray-300 shadow-sm">
          <Search size={16} />
        </div>
      )}
      <span>{text}</span>
    </div>
  );
}

const selectCls =
  "h-10 w-full rounded-xl border border-gray-200 bg-white px-3 text-sm text-gray-700 transition-colors focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20";

const headerCellCls =
  "px-4 py-3 text-left text-xs font-medium text-gray-500 whitespace-nowrap";

const bodyCellCls =
  "px-4 py-3 text-sm text-gray-700 align-middle";
