"use client";

import { Search, RotateCcw, ChevronDown, Check } from "lucide-react";
import { useState, useRef, useEffect } from "react";
import { cn } from "@/shared/lib/utils";
import type { VehicleFilters, VehicleType } from "@/features/catalog/inventory/types/vehicle";
import {
  PRODUCT_TYPES,
  STOCK_STATUSES,
  VEHICLE_CATEGORIES,
  VEHICLE_STATUSES,
  VEHICLE_TYPES,
} from "@/features/catalog/inventory/types/vehicle";

interface FilterBarProps {
  filters: VehicleFilters;
  onChange: (f: Partial<VehicleFilters>) => void;
  onReset: () => void;
  vehicleTypes?: VehicleType[];
  hideProductTypeFilter?: boolean;
}

export function FilterBar({
  filters,
  onChange,
  onReset,
  vehicleTypes = VEHICLE_TYPES,
  hideProductTypeFilter = false,
}: FilterBarProps) {
  return (
    <div className="space-y-3">
      <div>
        <p className="text-xs font-medium text-gray-500">更多筛选</p>
      </div>
      <div className="flex items-end gap-3 flex-wrap">
        {!hideProductTypeFilter && (
          <CustomSelect
            label="商品类型"
            value={filters.product_type ?? "全部"}
            options={["全部", ...PRODUCT_TYPES]}
            onChange={(v) => onChange({
              product_type: v,
              vehicle_category: v === "整车" ? filters.vehicle_category : "全部",
              vehicle_type: "全部",
            })}
          />
        )}
        <CustomSelect
          label="库存状态"
          value={filters.stock_status}
          options={["全部", ...STOCK_STATUSES.filter((s) => s !== "全部")]}
          onChange={(v) => onChange({ stock_status: v })}
        />
        <CustomSelect
          label="商品状态"
          value={filters.status}
          options={["全部", ...VEHICLE_STATUSES]}
          onChange={(v) => onChange({ status: v })}
        />
        {filters.product_type === "整车" && (
          <CustomSelect
            label="整车大类"
            value={filters.vehicle_category}
            options={["全部", ...VEHICLE_CATEGORIES]}
            onChange={(v) => {
              onChange({ vehicle_category: v, vehicle_type: "全部" });
            }}
          />
        )}
        {/* 仅整车-三轮车时展示车型子类型筛选 */}
        {filters.product_type === "整车" && filters.vehicle_category === "三轮车" && (
          <CustomSelect
            label="车型筛选"
            value={filters.vehicle_type}
            options={["全部", ...vehicleTypes]}
            onChange={(v) => onChange({ vehicle_type: v })}
          />
        )}

        <div className="h-8 w-px bg-gray-100 self-end mb-0.5 flex-shrink-0" />

        <button
          onClick={onReset}
          className="flex items-center gap-1.5 h-10 px-3.5 text-sm text-gray-500 border border-gray-200 rounded-xl hover:bg-gray-50 transition-colors whitespace-nowrap flex-shrink-0 self-end"
        >
          <RotateCcw size={13} />
          重置
        </button>
      </div>
    </div>
  );
}

/* ─── 自定义下拉 ─── */

interface CustomSelectProps {
  label: string;
  value: string;
  options: string[];
  onChange: (v: string) => void;
}

function CustomSelect({ label, value, options, onChange }: CustomSelectProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelStyle, setPanelStyle] = useState<React.CSSProperties>({});

  // 计算面板位置（fixed，相对视口定位）
  function updatePosition() {
    if (!triggerRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    setPanelStyle({
      position: "fixed",
      top: rect.bottom + 4,
      left: rect.left,
      width: rect.width,
      zIndex: 9999,
    });
  }

  function handleOpen() {
    updatePosition();
    setOpen(true);
  }

  // 点击外部关闭
  useEffect(() => {
    if (!open) return;
    function handleClickOutside(e: MouseEvent) {
      if (
        panelRef.current?.contains(e.target as Node) ||
        triggerRef.current?.contains(e.target as Node)
      )
        return;
      setOpen(false);
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [open]);

  // 滚动/缩放时同步位置
  useEffect(() => {
    if (!open) return;
    function sync() { updatePosition(); }
    window.addEventListener("scroll", sync, true);
    window.addEventListener("resize", sync);
    return () => {
      window.removeEventListener("scroll", sync, true);
      window.removeEventListener("resize", sync);
    };
  }, [open]);

  return (
    <div className="flex flex-col gap-1.5 w-[140px] flex-shrink-0">
      <label className="text-xs font-medium text-gray-500 leading-none select-none">
        {label}
      </label>

      {/* 触发按钮 */}
      <button
        ref={triggerRef}
        type="button"
        onClick={() => (open ? setOpen(false) : handleOpen())}
        className={cn(
          "flex items-center justify-between h-10 px-3 text-sm border rounded-xl bg-white",
          "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400 transition-colors",
          open ? "border-blue-400 ring-2 ring-blue-500/20" : "border-gray-200 hover:border-gray-300"
        )}
      >
        <span className="text-gray-800 truncate">{value || "全部"}</span>
        <ChevronDown
          size={13}
          className={cn(
            "text-gray-400 flex-shrink-0 ml-1 transition-transform duration-150",
            open && "rotate-180"
          )}
        />
      </button>

      {/* 面板（fixed 定位，不影响文档流）*/}
      {open && (
        <div
          ref={panelRef}
          style={panelStyle}
          className="bg-white border border-gray-200 rounded-lg shadow-lg py-1 overflow-hidden"
        >
          {options.map((opt) => (
            <button
              key={opt}
              type="button"
              onClick={() => { onChange(opt); setOpen(false); }}
              className={cn(
                "flex items-center justify-between w-full px-3 py-2 text-sm text-left transition-colors",
                opt === value
                  ? "text-blue-600 bg-blue-50"
                  : "text-gray-700 hover:bg-gray-50"
              )}
            >
              {opt}
              {opt === value && <Check size={13} className="flex-shrink-0 ml-1" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/* ─── 搜索框 ─── */

interface SearchBarProps {
  value: string;
  onChange: (v: string) => void;
  onSearch: () => void;
}

export function SearchBar({ value, onChange, onSearch }: SearchBarProps) {
  return (
    <div className="relative w-full lg:w-[320px]">
      <Search
        size={14}
        className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none"
      />
      <input
        type="text"
        placeholder="搜索商品名称、规格或所属车型"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && onSearch()}
        className={cn(
          "h-10 w-full pl-9 pr-4 text-sm border border-gray-200 rounded-xl",
          "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
          "placeholder:text-gray-400 bg-white"
        )}
      />
    </div>
  );
}
