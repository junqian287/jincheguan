"use client";

import { useEffect, useRef, useState } from "react";
import {
  Package, Boxes, AlertTriangle, XCircle, Info,
  Search, RotateCcw, ChevronLeft, ChevronRight, ChevronDown, Check,
} from "lucide-react";
import Image from "next/image";
import { cn } from "@/lib/utils";
import {
  useVehicles,
  useStockStats,
  useBrands,
} from "@/lib/hooks/useVehicles";
import type {
  Vehicle,
  VehicleFilters,
} from "@/types/vehicle";
import {
  VEHICLE_CATEGORIES,
  VEHICLE_TYPES,
  STOCK_STATUSES,
  getTotalStock,
  getSalePrice,
  getStockStatusLabel,
  getDisplayImage,
} from "@/types/vehicle";
import { formatPrice } from "@/lib/utils";

const PAGE_SIZE = 15;

const DEFAULT_FILTERS: VehicleFilters = {
  status: "全部",
  vehicle_category: "全部",
  vehicle_type: "全部",
  stock_status: "全部",
  search: "",
};

export default function StockPage() {
  const [filters, setFilters] = useState<VehicleFilters>(DEFAULT_FILTERS);
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);

  const { data: brandsData = [] } = useBrands();
  const { data: stats } = useStockStats();

  const queryFilters = {
    ...filters,
    brand: filters.brand === "全部" ? undefined : filters.brand,
  };

  const { data, isLoading } = useVehicles(queryFilters);
  const vehicles = data?.items ?? [];

  const totalFiltered = vehicles.length;
  const totalPages = Math.max(1, Math.ceil(totalFiltered / PAGE_SIZE));
  const pagedVehicles = vehicles.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  function handleReset() {
    setFilters(DEFAULT_FILTERS);
    setSearchInput("");
    setPage(0);
  }

  function handleSearch() {
    setFilters((prev) => ({ ...prev, search: searchInput }));
    setPage(0);
  }

  const statCards = [
    {
      label: "车型总数",
      value: stats?.total_models ?? "—",
      icon: Package,
      color: "bg-blue-50 text-blue-600",
    },
    {
      label: "库存总量",
      value: stats?.total_stock ?? "—",
      icon: Boxes,
      color: "bg-green-50 text-green-600",
    },
    {
      label: "低库存车型数",
      value: stats?.low_stock_models ?? "—",
      icon: AlertTriangle,
      color: "bg-amber-50 text-amber-600",
    },
    {
      label: "缺货车型数",
      value: stats?.out_of_stock_models ?? "—",
      icon: XCircle,
      color: "bg-red-50 text-red-600",
    },
  ];

  return (
    <div className="flex flex-col h-full bg-gray-50">
      {/* 顶部标题栏 */}
      <header className="bg-white border-b border-gray-100 px-8 h-14 flex items-center justify-between flex-shrink-0">
        <h1 className="text-sm font-semibold text-gray-900">库存查看中心</h1>
      </header>

      <div className="flex-1 overflow-auto">
        <div className="px-8 py-5 space-y-5">
          <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 flex items-start gap-3">
            <div className="w-8 h-8 rounded-lg bg-amber-100 text-amber-700 flex items-center justify-center flex-shrink-0">
              <Info size={16} />
            </div>
            <div className="min-w-0">
              <p className="text-sm font-medium text-amber-900">当前页面先作为库存查看入口</p>
              <p className="text-xs text-amber-800 mt-1 leading-5">
                商品管理和库存查看页都不再作为正式加库存入口。后续库存增加请通过入库管理处理，
                库存减少请通过出库或销售流程处理，盘点差异再走库存调整。
              </p>
            </div>
          </div>

          {/* ── 统计卡片 ── */}
          <div className="grid grid-cols-4 gap-4">
            {statCards.map((card) => (
              <div
                key={card.label}
                className="bg-white rounded-xl border border-gray-100 p-5 flex items-center gap-4"
              >
                <div className={cn("w-11 h-11 rounded-xl flex items-center justify-center", card.color)}>
                  <card.icon size={20} />
                </div>
                <div>
                  <p className="text-xs text-gray-400">{card.label}</p>
                  <p className="text-2xl font-bold text-gray-900 mt-0.5">
                    {typeof card.value === "number" ? card.value.toLocaleString() : card.value}
                  </p>
                </div>
              </div>
            ))}
          </div>

          {/* ── 筛选栏 ── */}
          <div className="bg-white rounded-xl border border-gray-100 px-5 py-4">
            <div className="flex items-end gap-3 flex-wrap">
              <FilterSelect
                label="品牌"
                value={filters.brand ?? "全部"}
                options={["全部", ...brandsData]}
                onChange={(v) => { setFilters((f) => ({ ...f, brand: v })); setPage(0); }}
              />
              <FilterSelect
                label="车型分类"
                value={filters.vehicle_category}
                options={["全部", ...VEHICLE_CATEGORIES]}
                onChange={(v) => { setFilters((f) => ({ ...f, vehicle_category: v, vehicle_type: "全部" })); setPage(0); }}
              />
              {filters.vehicle_category === "三轮车" && (
                <FilterSelect
                  label="子类型"
                  value={filters.vehicle_type}
                  options={["全部", ...VEHICLE_TYPES]}
                  onChange={(v) => { setFilters((f) => ({ ...f, vehicle_type: v })); setPage(0); }}
                />
              )}
              <FilterSelect
                label="库存状态"
                value={filters.stock_status}
                options={STOCK_STATUSES}
                onChange={(v) => { setFilters((f) => ({ ...f, stock_status: v })); setPage(0); }}
              />

              {/* 搜索 */}
              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-medium text-gray-500">搜索</label>
                <div className="relative">
                  <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
                  <input
                    type="text"
                    placeholder="搜索车型名称或型号"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    className="h-9 pl-8 pr-3 text-sm border border-gray-200 rounded-lg w-48 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400 placeholder:text-gray-400"
                  />
                </div>
              </div>

              <button
                onClick={handleReset}
                className="flex items-center gap-1.5 h-9 px-3 text-sm text-gray-500 border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors whitespace-nowrap flex-shrink-0 self-end"
              >
                <RotateCcw size={13} />
                重置
              </button>
            </div>
          </div>

          {/* ── 表格 ── */}
          <div className="bg-white rounded-xl border border-gray-100 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100 bg-gray-50/60">
                    <th className="text-left py-3 px-4 font-medium text-gray-500 text-xs">车型图片</th>
                    <th className="text-left py-3 px-4 font-medium text-gray-500 text-xs">车型名称</th>
                    <th className="text-left py-3 px-4 font-medium text-gray-500 text-xs">品牌</th>
                    <th className="text-left py-3 px-4 font-medium text-gray-500 text-xs">分类</th>
                    <th className="text-left py-3 px-4 font-medium text-gray-500 text-xs">电池规格</th>
                    <th className="text-center py-3 px-4 font-medium text-gray-500 text-xs">当前库存</th>
                    <th className="text-center py-3 px-4 font-medium text-gray-500 text-xs">预警值</th>
                    <th className="text-center py-3 px-4 font-medium text-gray-500 text-xs">状态</th>
                    <th className="text-right py-3 px-4 font-medium text-gray-500 text-xs">售价</th>
                    <th className="text-center py-3 px-4 font-medium text-gray-500 text-xs">最后更新</th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={10} className="py-20 text-center text-gray-400">
                        <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin inline-block" />
                      </td>
                    </tr>
                  ) : pagedVehicles.length === 0 ? (
                    <tr>
                      <td colSpan={10} className="py-20 text-center text-gray-400 text-sm">
                        暂无匹配数据
                      </td>
                    </tr>
                  ) : (
                    pagedVehicles.map((v) => (
                      <StockRow
                        key={v.id}
                        vehicle={v}
                      />
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* ── 分页 ── */}
            {totalFiltered > 0 && (
              <div className="flex items-center justify-between px-4 py-3 border-t border-gray-100 text-xs text-gray-500">
                <span>
                  显示 {page * PAGE_SIZE + 1} 到{" "}
                  {Math.min((page + 1) * PAGE_SIZE, totalFiltered)} 共{" "}
                  {totalFiltered} 条记录
                </span>
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                    disabled={page === 0}
                    className="w-8 h-8 flex items-center justify-center rounded-lg border border-gray-200 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    <ChevronLeft size={14} />
                  </button>
                  {Array.from({ length: totalPages }, (_, i) => (
                    <button
                      key={i}
                      onClick={() => setPage(i)}
                      className={cn(
                        "w-8 h-8 flex items-center justify-center rounded-lg text-xs font-medium transition-colors",
                        i === page
                          ? "bg-blue-600 text-white"
                          : "border border-gray-200 text-gray-600 hover:bg-gray-50"
                      )}
                    >
                      {i + 1}
                    </button>
                  ))}
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                    disabled={page >= totalPages - 1}
                    className="w-8 h-8 flex items-center justify-center rounded-lg border border-gray-200 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    <ChevronRight size={14} />
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

    </div>
  );
}

/* ─── 表格行 ─── */

function StockRow({
  vehicle,
}: {
  vehicle: Vehicle;
}) {
  const totalStock = getTotalStock(vehicle);
  const salePrice = getSalePrice(vehicle);
  const imgUrl = getDisplayImage(vehicle);
  const statusLabel = getStockStatusLabel(vehicle);
  const category = vehicle.vehicle_type
    ? `${vehicle.vehicle_category === "三轮车" ? "" : vehicle.vehicle_category + " "}${vehicle.vehicle_type}`
    : vehicle.vehicle_category;

  const statusStyles: Record<string, string> = {
    库存正常: "bg-green-50 text-green-700 border-green-200",
    低库存: "bg-amber-50 text-amber-700 border-amber-200",
    缺货: "bg-red-50 text-red-700 border-red-200",
  };

  return (
    <tr className="border-b border-gray-50 hover:bg-gray-50/50 transition-colors">
      {/* 图片 */}
      <td className="py-3 px-4">
        <div className="w-12 h-12 rounded-lg bg-gray-100 overflow-hidden relative flex-shrink-0">
          {imgUrl ? (
            <Image src={imgUrl} alt={vehicle.model_name} fill className="object-cover" unoptimized />
          ) : (
            <div className="w-full h-full flex items-center justify-center text-gray-300">
              <Package size={16} />
            </div>
          )}
        </div>
      </td>
      {/* 名称 */}
      <td className="py-3 px-4 font-medium text-gray-900 max-w-[160px] truncate">
        {vehicle.model_name}
      </td>
      {/* 品牌 */}
      <td className="py-3 px-4 text-gray-600">{vehicle.brand}</td>
      {/* 分类 */}
      <td className="py-3 px-4 text-gray-600">{category}</td>
      {/* 电池 */}
      <td className="py-3 px-4 text-gray-600">{vehicle.battery_spec ?? "—"}</td>
      {/* 当前库存 */}
      <td className="py-3 px-4 text-center">
        <span
          className={cn(
            "text-lg font-bold",
            totalStock === 0
              ? "text-red-500"
              : totalStock <= vehicle.stock_warning
                ? "text-amber-500"
                : "text-blue-600"
          )}
        >
          {totalStock}
        </span>
      </td>
      {/* 预警值 */}
      <td className="py-3 px-4 text-center text-gray-500">{vehicle.stock_warning}</td>
      {/* 状态 */}
      <td className="py-3 px-4 text-center">
        <span
          className={cn(
            "inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border",
            statusStyles[statusLabel] ?? "bg-gray-50 text-gray-600 border-gray-200"
          )}
        >
          {statusLabel}
        </span>
      </td>
      {/* 售价 */}
      <td className="py-3 px-4 text-right text-gray-700 font-medium">
        {salePrice !== null ? `¥${formatPrice(salePrice)}` : "—"}
      </td>
      {/* 最后更新 */}
      <td className="py-3 px-4 text-center text-gray-400 text-xs">
        {new Date(vehicle.updated_at).toLocaleDateString("zh-CN", {
          year: "numeric",
          month: "2-digit",
          day: "2-digit",
        })}
      </td>
    </tr>
  );
}

/* ─── 筛选下拉 ─── */

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (v: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelStyle, setPanelStyle] = useState<React.CSSProperties>({});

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

  useEffect(() => {
    if (!open) return;
    function handleClickOutside(e: MouseEvent) {
      if (
        panelRef.current?.contains(e.target as Node) ||
        triggerRef.current?.contains(e.target as Node)
      ) {
        return;
      }
      setOpen(false);
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function sync() {
      updatePosition();
    }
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
              onClick={() => {
                onChange(opt);
                setOpen(false);
              }}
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
