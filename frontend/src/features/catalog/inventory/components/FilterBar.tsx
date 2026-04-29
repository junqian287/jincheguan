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
      <p className="label-caps">更多筛选</p>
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
        {filters.product_type === "整车" && filters.vehicle_category === "三轮车" && (
          <CustomSelect
            label="车型筛选"
            value={filters.vehicle_type}
            options={["全部", ...vehicleTypes]}
            onChange={(v) => onChange({ vehicle_type: v })}
          />
        )}

        <div className="h-6 w-px self-end mb-2 flex-shrink-0" style={{ backgroundColor: "var(--color-hairline)" }} />

        <button onClick={onReset} className="btn-outline self-end">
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
    <div className="flex flex-col gap-1.5 w-[150px] flex-shrink-0">
      <label className="label-caps select-none">{label}</label>

      <button
        ref={triggerRef}
        type="button"
        onClick={() => (open ? setOpen(false) : handleOpen())}
        className="input-ink flex items-center justify-between text-left"
        style={{
          borderColor: open ? "var(--color-ink)" : "var(--color-hairline)",
        }}
      >
        <span className="truncate" style={{ color: "var(--color-ink)" }}>
          {value || "全部"}
        </span>
        <ChevronDown
          size={12}
          className={cn("flex-shrink-0 ml-1 transition-transform duration-150", open && "rotate-180")}
          style={{ color: "var(--color-ink-faint)" }}
        />
      </button>

      {open && (
        <div
          ref={panelRef}
          style={{
            ...panelStyle,
            backgroundColor: "var(--color-surface)",
            border: "1px solid var(--color-hairline)",
            borderRadius: "var(--radius-md)",
            boxShadow: "var(--shadow-sm)",
          }}
          className="py-1 overflow-hidden"
        >
          {options.map((opt) => {
            const isActive = opt === value;
            return (
              <button
                key={opt}
                type="button"
                onClick={() => {
                  onChange(opt);
                  setOpen(false);
                }}
                className="flex items-center justify-between w-full px-3 py-2 text-[13px] text-left transition-colors"
                style={{
                  color: isActive ? "var(--color-ink)" : "var(--color-ink-muted)",
                  backgroundColor: isActive ? "var(--color-surface-muted)" : "transparent",
                  fontWeight: isActive ? 500 : 400,
                }}
                onMouseEnter={(e) => {
                  if (!isActive) e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                }}
                onMouseLeave={(e) => {
                  if (!isActive) e.currentTarget.style.backgroundColor = "transparent";
                }}
              >
                {opt}
                {isActive && <Check size={12} className="flex-shrink-0 ml-1" style={{ color: "var(--color-ink)" }} />}
              </button>
            );
          })}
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
        size={13}
        className="absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none"
        style={{ color: "var(--color-ink-faint)" }}
      />
      <input
        type="text"
        placeholder="搜索商品名称、规格或所属车型"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && onSearch()}
        className="input-ink w-full pr-8"
      />
    </div>
  );
}
