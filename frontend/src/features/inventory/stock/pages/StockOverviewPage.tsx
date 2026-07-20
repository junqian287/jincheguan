"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  Package,
  Search,
  RotateCcw,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Check,
} from "lucide-react";
import Image from "next/image";
import { cn } from "@/shared/lib/utils";
import { VehicleUnitsModal } from "@/features/inventory/stock/components";
import {
  useVehicles,
  useBrands,
  useVehicleTypes,
} from "@/features/catalog/inventory/hooks/useVehicles";
import type {
  Vehicle,
  VehicleFilters,
} from "@/features/catalog/inventory/types/vehicle";
import {
  VEHICLE_CATEGORIES,
  PRODUCT_TYPES,
  getProductTypeLabel,
  getTotalStock,
  getStockCostTotal,
  getDisplayImage,
} from "@/features/catalog/inventory/types/vehicle";
import { formatPrice } from "@/shared/lib/utils";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";

const PAGE_SIZE = 15;
const PRIORITY_BRAND = "金彭";
const PRODUCT_TYPE_ORDER = ["整车", "电池", "配件"];
const CATEGORY_ORDER = ["三轮车", "两轮车"];

function getVehicleTypeSortOrder(vehicle: Vehicle, vehicleTypes: string[]) {
  if (vehicle.vehicle_category !== "三轮车") return -1;
  if (!vehicle.vehicle_type) return vehicleTypes.length;
  const index = vehicleTypes.indexOf(vehicle.vehicle_type);
  return index === -1 ? vehicleTypes.length : index;
}

const DEFAULT_FILTERS: VehicleFilters = {
  product_type: "全部",
  vehicle_category: "全部",
  vehicle_type: "全部",
  search: "",
};

export default function StockPage() {
  const { user } = useAuth();
  const showCost = hasPermission(user, "cost.view");
  const columnCount = showCost ? 9 : 8;
  const [filters, setFilters] = usePersistentPageState<VehicleFilters>("stock.filters", DEFAULT_FILTERS);
  const [searchInput, setSearchInput] = usePersistentPageState("stock.searchInput", "");
  const [page, setPage] = usePersistentPageState("stock.page", 0);
  const [selectedVehicle, setSelectedVehicle] = useState<Vehicle | null>(null);

  const { data: brandsData = [] } = useBrands(filters.product_type ?? "全部");
  const { data: vehicleTypeDefinitions = [] } = useVehicleTypes();
  const vehicleTypes = useMemo(
    () => vehicleTypeDefinitions.map((item) => item.name),
    [vehicleTypeDefinitions]
  );

  const queryFilters = {
    ...filters,
    brand: filters.brand === "全部" ? undefined : filters.brand,
  };

  const { data, isLoading } = useVehicles(queryFilters);
  const vehicles = useMemo(() => data?.items ?? [], [data]);
  const sortedVehicles = useMemo(() => {
    const brandOrder = new Map<string, number>();
    let nextBrandIndex = 1;

    vehicles.forEach((vehicle) => {
      if (brandOrder.has(vehicle.brand)) return;
      if (vehicle.brand === PRIORITY_BRAND) {
        brandOrder.set(vehicle.brand, 0);
        return;
      }
      brandOrder.set(vehicle.brand, nextBrandIndex);
      nextBrandIndex += 1;
    });

    return [...vehicles].sort((left, right) => {
      const leftBrandOrder = brandOrder.get(left.brand) ?? Number.MAX_SAFE_INTEGER;
      const rightBrandOrder = brandOrder.get(right.brand) ?? Number.MAX_SAFE_INTEGER;
      if (leftBrandOrder !== rightBrandOrder) {
        return leftBrandOrder - rightBrandOrder;
      }

      if (left.brand !== right.brand) {
        return left.brand.localeCompare(right.brand, "zh-CN");
      }

      const leftProductTypeOrder = PRODUCT_TYPE_ORDER.indexOf(left.product_type);
      const rightProductTypeOrder = PRODUCT_TYPE_ORDER.indexOf(right.product_type);
      if (leftProductTypeOrder !== rightProductTypeOrder) {
        return leftProductTypeOrder - rightProductTypeOrder;
      }

      if (left.product_type === "整车" && right.product_type === "整车") {
        const leftCategoryOrder = CATEGORY_ORDER.indexOf(left.vehicle_category ?? "两轮车");
        const rightCategoryOrder = CATEGORY_ORDER.indexOf(right.vehicle_category ?? "两轮车");
        if (leftCategoryOrder !== rightCategoryOrder) {
          return leftCategoryOrder - rightCategoryOrder;
        }

        const leftTypeOrder = getVehicleTypeSortOrder(left, vehicleTypes);
        const rightTypeOrder = getVehicleTypeSortOrder(right, vehicleTypes);
        if (leftTypeOrder !== rightTypeOrder) {
          return leftTypeOrder - rightTypeOrder;
        }
      }

      return left.model_name.localeCompare(right.model_name, "zh-CN");
    });
  }, [vehicleTypes, vehicles]);

  const totalFiltered = sortedVehicles.length;
  const totalPages = Math.max(1, Math.ceil(totalFiltered / PAGE_SIZE));
  const pagedVehicles = sortedVehicles.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  function handleReset() {
    setFilters(DEFAULT_FILTERS);
    setSearchInput("");
    setPage(0);
  }

  function handleSearch() {
    setFilters((prev) => ({ ...prev, search: searchInput }));
    setPage(0);
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <div className="flex-1 overflow-auto">
        <div className="space-y-6 px-6 py-5 sm:px-10 sm:py-6 lg:px-14">
          {/* Filter bar ---------------------------------------------- */}
          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterSelect
                label="商品类型"
                value={filters.product_type ?? "全部"}
                options={["全部", ...PRODUCT_TYPES]}
                getOptionLabel={getProductTypeLabel}
                onChange={(v) => {
                  setFilters((f) => ({
                    ...f,
                    product_type: v,
                    vehicle_category: v === "整车" ? f.vehicle_category : "全部",
                    vehicle_type: "全部",
                  }));
                  setPage(0);
                }}
              />
              <FilterSelect
                label="品牌"
                value={filters.brand ?? "全部"}
                options={["全部", ...brandsData]}
                onChange={(v) => {
                  setFilters((f) => ({ ...f, brand: v }));
                  setPage(0);
                }}
              />
              {filters.product_type === "整车" && (
                <FilterSelect
                  label="车型分类"
                  value={filters.vehicle_category}
                  options={["全部", ...VEHICLE_CATEGORIES]}
                  onChange={(v) => {
                    setFilters((f) => ({ ...f, vehicle_category: v, vehicle_type: "全部" }));
                    setPage(0);
                  }}
                />
              )}
              {filters.product_type === "整车" && filters.vehicle_category === "三轮车" && (
                <FilterSelect
                  label="子类型"
                  value={filters.vehicle_type}
                  options={["全部", ...vehicleTypes]}
                  onChange={(v) => {
                    setFilters((f) => ({ ...f, vehicle_type: v }));
                    setPage(0);
                  }}
                />
              )}
              <div className="flex flex-col gap-1.5">
                <label className="label-caps">搜索</label>
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-subtle)" }}
                  />
                  <input
                    type="text"
                    placeholder="商品名称 / 规格 / 适配车型"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    className="input-ink w-60 pr-8"
                  />
                </div>
              </div>

              <button
                onClick={handleReset}
                className="btn-outline self-end"
                title="重置筛选"
              >
                <RotateCcw size={13} />
                重置
              </button>
              <button onClick={handleSearch} className="btn-ink self-end">
                <Search size={13} />
                搜索
              </button>
            </div>
          </section>

          {/* Table --------------------------------------------------- */}
          <section className="card-flat overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <TH>图片</TH>
                    <TH>商品名称</TH>
                    <TH>品牌</TH>
                    <TH>分类</TH>
                    <TH>规格/适配</TH>
                    <TH>仓库库存</TH>
                    <TH align="center">当前库存</TH>
                    {showCost && <TH align="right">库存进价总额</TH>}
                    <TH align="center">最后更新</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={columnCount} className="py-20 text-center">
                        <div
                          className="mx-auto h-5 w-5 animate-spin rounded-full"
                          style={{
                            border: "2px solid var(--color-hairline)",
                            borderTopColor: "var(--color-ink)",
                          }}
                        />
                      </td>
                    </tr>
                  ) : pagedVehicles.length === 0 ? (
                    <tr>
                      <td
                        colSpan={columnCount}
                        className="py-20 text-center text-[13px]"
                        style={{ color: "var(--color-ink-subtle)" }}
                      >
                        暂无匹配数据
                      </td>
                    </tr>
                  ) : (
                    pagedVehicles.map((v) => (
                      <StockRow
                        key={v.id}
                        vehicle={v}
                        showCost={showCost}
                        onOpenUnits={setSelectedVehicle}
                      />
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination ----------------------------------------- */}
            {totalFiltered > 0 && (
              <div
                className="flex items-center justify-between px-5 py-3 text-[12px]"
                style={{
                  borderTop: "1px solid var(--color-hairline)",
                  color: "var(--color-ink-muted)",
                }}
              >
                <span>
                  显示 <span className="font-mono">{page * PAGE_SIZE + 1}</span>
                  <span className="mx-1" style={{ color: "var(--color-ink-faint)" }}>
                    –
                  </span>
                  <span className="font-mono">
                    {Math.min((page + 1) * PAGE_SIZE, totalFiltered)}
                  </span>
                  <span className="mx-1.5" style={{ color: "var(--color-ink-faint)" }}>
                    ·
                  </span>
                  共 <span className="font-mono">{totalFiltered}</span> 条
                </span>
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                    disabled={page === 0}
                    className="btn-outline h-7 w-7 p-0 disabled:opacity-40"
                    aria-label="上一页"
                  >
                    <ChevronLeft size={13} />
                  </button>
                  {Array.from({ length: totalPages }, (_, i) => (
                    <button
                      key={i}
                      onClick={() => setPage(i)}
                      className="h-7 min-w-7 rounded-md px-2 text-[12px] font-mono font-medium transition-colors"
                      style={
                        i === page
                          ? {
                              backgroundColor: "var(--color-ink)",
                              color: "hsl(0 0% 100%)",
                            }
                          : {
                              backgroundColor: "transparent",
                              color: "var(--color-ink-muted)",
                            }
                      }
                    >
                      {i + 1}
                    </button>
                  ))}
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                    disabled={page >= totalPages - 1}
                    className="btn-outline h-7 w-7 p-0 disabled:opacity-40"
                    aria-label="下一页"
                  >
                    <ChevronRight size={13} />
                  </button>
                </div>
              </div>
            )}
          </section>
        </div>
      </div>

      <VehicleUnitsModal
        vehicle={selectedVehicle}
        open={Boolean(selectedVehicle)}
        onClose={() => setSelectedVehicle(null)}
      />
    </div>
  );
}

/* ──────────────────────────────────────────────────────────────────────────
   Subcomponents
   ──────────────────────────────────────────────────────────────────────── */

function StockRow({
  vehicle,
  showCost,
  onOpenUnits,
}: {
  vehicle: Vehicle;
  showCost: boolean;
  onOpenUnits: (vehicle: Vehicle) => void;
}) {
  const totalStock = getTotalStock(vehicle);
  const stockCostTotal = getStockCostTotal(vehicle);
  const imgUrl = getDisplayImage(vehicle);
  const isVehicleProduct = vehicle.product_type === "整车";
  const isBatteryProduct = vehicle.product_type === "电池";
  const vehicleCategory = vehicle.vehicle_category ?? "未分类";
  const category = isVehicleProduct
    ? vehicle.vehicle_type
      ? `${vehicleCategory === "三轮车" ? "" : `${vehicleCategory} `}${vehicle.vehicle_type}`
      : vehicleCategory
    : vehicle.product_type;
  const detail = isVehicleProduct
    ? vehicle.battery_spec ?? "—"
    : isBatteryProduct
      ? "—"
      : vehicle.compatible_model ?? "—";

  return (
    <tr
      className={cn(
        "transition-colors",
        isVehicleProduct ? "cursor-pointer" : "cursor-default"
      )}
      style={{ borderTop: "1px solid var(--color-hairline)" }}
      onClick={() => {
        if (isVehicleProduct) onOpenUnits(vehicle);
      }}
      onMouseEnter={(e) => {
        if (isVehicleProduct) e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.backgroundColor = "";
      }}
    >
      <td className="px-4 py-3">
        <div
          className="relative h-11 w-11 shrink-0 overflow-hidden rounded-md"
          style={{
            backgroundColor: "var(--color-surface-muted)",
            boxShadow: "inset 0 0 0 1px var(--color-hairline)",
          }}
        >
          {imgUrl ? (
            <Image
              src={imgUrl}
              alt={vehicle.model_name}
              fill
              className="object-cover"
              unoptimized
            />
          ) : (
            <div
              className="flex h-full w-full items-center justify-center"
              style={{ color: "var(--color-ink-faint)" }}
            >
              <Package size={14} />
            </div>
          )}
        </div>
      </td>
      <td className="px-4 py-3 max-w-[200px]">
        <div
          className="truncate"
          style={{ color: "var(--color-ink)", fontWeight: 500 }}
        >
          {vehicle.model_name}
        </div>
      </td>
      <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
        {vehicle.brand}
      </td>
      <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
        {category}
      </td>
      <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
        {detail}
      </td>
      <td className="px-4 py-3" style={{ color: "var(--color-ink-muted)" }}>
        {vehicle.warehouse_stocks && vehicle.warehouse_stocks.length > 0 ? (
          <div className="flex flex-wrap gap-1.5">
            {vehicle.warehouse_stocks.map((stock) => (
              <span key={stock.warehouse_name} className="pill whitespace-nowrap">
                {stock.warehouse_name}
                <span className="ml-1 font-mono tabular-nums" style={{ color: "var(--color-ink)" }}>
                  {stock.quantity}
                </span>
              </span>
            ))}
          </div>
        ) : "—"}
      </td>
      <td className="px-4 py-3 text-center">
        <span
          className="font-mono text-[18px] tabular-nums"
          style={{ color: "var(--color-ink)", fontWeight: 500 }}
        >
          {totalStock}
        </span>
      </td>
      {showCost && (
        <td
          className="px-4 py-3 text-right font-mono tabular-nums"
          style={{ color: "var(--color-ink)", fontWeight: 500 }}
        >
          {stockCostTotal !== null ? `¥${formatPrice(stockCostTotal)}` : "—"}
        </td>
      )}
      <td
        className="px-4 py-3 text-center text-[11px] font-mono"
        style={{ color: "var(--color-ink-subtle)" }}
      >
        {new Date(vehicle.updated_at).toLocaleDateString("zh-CN", {
          year: "numeric",
          month: "2-digit",
          day: "2-digit",
        })}
      </td>
    </tr>
  );
}

function TH({
  children,
  align = "left",
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
}) {
  return (
    <th
      className="label-caps px-4 py-3"
      style={{
        textAlign: align,
        backgroundColor: "var(--color-surface-muted)",
      }}
    >
      {children}
    </th>
  );
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
  getOptionLabel = (v) => v,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (v: string) => void;
  getOptionLabel?: (v: string) => string;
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
    <div className="flex w-[148px] shrink-0 flex-col gap-1.5">
      <label className="label-caps select-none">{label}</label>
      <button
        ref={triggerRef}
        type="button"
        onClick={() => (open ? setOpen(false) : handleOpen())}
        className="input-ink flex items-center justify-between"
        style={
          open
            ? {
                borderColor: "var(--color-focus-line)",
                backgroundColor: "var(--color-focus-surface)",
                boxShadow: "none",
              }
            : undefined
        }
      >
        <span className="truncate" style={{ color: "var(--color-ink)" }}>
          {getOptionLabel(value) || "全部"}
        </span>
        <ChevronDown
          size={13}
          className={cn(
            "ml-1 shrink-0 transition-transform duration-150",
            open && "rotate-180"
          )}
          style={{ color: "var(--color-ink-subtle)" }}
        />
      </button>

      {open && (
        <div
          ref={panelRef}
          style={panelStyle}
          className="animate-fade-in-up overflow-hidden rounded-md"
        >
          <div
            className="overflow-y-auto py-1"
            style={{
              maxHeight: "280px",
              backgroundColor: "var(--color-surface)",
              boxShadow:
                "inset 0 0 0 1px var(--color-hairline), 0 12px 32px -12px rgb(0 0 0 / 0.15)",
            }}
          >
            {options.map((opt) => {
              const active = opt === value;
              return (
                <button
                  key={opt}
                  type="button"
                  onClick={() => {
                    onChange(opt);
                    setOpen(false);
                  }}
                  className="flex w-full items-center justify-between px-3 py-2 text-left text-[13px] transition-colors"
                  style={{
                    backgroundColor: active ? "var(--color-surface-muted)" : "transparent",
                    color: active ? "var(--color-ink)" : "var(--color-ink-muted)",
                  }}
                  onMouseEnter={(e) => {
                    if (!active)
                      e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                  }}
                  onMouseLeave={(e) => {
                    if (!active) e.currentTarget.style.backgroundColor = "transparent";
                  }}
              >
                {getOptionLabel(opt)}
                {active && <Check size={13} className="ml-1 shrink-0" />}
              </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
