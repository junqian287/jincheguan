"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  Package,
  Boxes,
  AlertTriangle,
  XCircle,
  Search,
  RotateCcw,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Check,
  CircleAlert,
} from "lucide-react";
import Image from "next/image";
import { cn } from "@/shared/lib/utils";
import { VehicleUnitsModal } from "@/features/inventory/stock/components";
import {
  useVehicles,
  useStockStats,
  useBrands,
} from "@/features/catalog/inventory/hooks/useVehicles";
import type {
  Vehicle,
  VehicleFilters,
} from "@/features/catalog/inventory/types/vehicle";
import {
  VEHICLE_CATEGORIES,
  PRODUCT_TYPES,
  VEHICLE_TYPES,
  STOCK_STATUSES,
  getTotalStock,
  getSalePrice,
  getStockStatusLabel,
  getDisplayImage,
} from "@/features/catalog/inventory/types/vehicle";
import { formatPrice } from "@/shared/lib/utils";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";

const PAGE_SIZE = 15;
const PRIORITY_BRAND = "金彭";
const PRODUCT_TYPE_ORDER = ["整车", "电池", "配件"];
const CATEGORY_ORDER = ["三轮车", "两轮车"];

function getVehicleTypeSortOrder(vehicle: Vehicle) {
  if (vehicle.vehicle_category !== "三轮车") return -1;
  if (!vehicle.vehicle_type) return VEHICLE_TYPES.length;
  const index = VEHICLE_TYPES.indexOf(vehicle.vehicle_type);
  return index === -1 ? VEHICLE_TYPES.length : index;
}

function StockStatusHelp() {
  const [open, setOpen] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function handleMouseDown(event: MouseEvent) {
      if (wrapperRef.current?.contains(event.target as Node)) return;
      setOpen(false);
    }
    document.addEventListener("mousedown", handleMouseDown);
    return () => document.removeEventListener("mousedown", handleMouseDown);
  }, [open]);

  return (
    <div ref={wrapperRef} className="relative inline-flex">
      <button
        type="button"
        aria-label="查看库存状态说明"
        onClick={() => setOpen((value) => !value)}
        className="inline-flex h-4 w-4 items-center justify-center rounded-full transition-colors"
        style={{
          backgroundColor: open ? "var(--color-accent-wash)" : "var(--color-surface)",
          color: open ? "var(--color-accent-pressed)" : "var(--color-ink-subtle)",
          boxShadow: "inset 0 0 0 1px var(--color-hairline)",
        }}
      >
        <CircleAlert size={10} strokeWidth={2.1} />
      </button>

      {open && (
        <div
          className="absolute left-1/2 top-6 z-20 w-72 -translate-x-1/2 animate-fade-in-up card-editorial p-4 text-left"
          style={{ borderRadius: "var(--radius-lg)" }}
        >
          <p className="label-caps mb-3">库存状态说明</p>
          <div className="space-y-2 text-[12px]">
            <HelpRow dot="var(--color-danger)" name="缺货" rule="当前库存 = 0" />
            <HelpRow dot="hsl(35 85% 50%)" name="低库存" rule="0 < 库存 ≤ 预警值" />
            <HelpRow dot="var(--color-success)" name="库存正常" rule="当前库存 > 预警值" />
          </div>
        </div>
      )}
    </div>
  );
}

function HelpRow({
  dot,
  name,
  rule,
}: {
  dot: string;
  name: string;
  rule: string;
}) {
  return (
    <div
      className="flex items-center gap-2 rounded-md px-2.5 py-1.5"
      style={{ backgroundColor: "var(--color-surface-muted)" }}
    >
      <span
        className="h-1.5 w-1.5 rounded-full shrink-0"
        style={{ backgroundColor: dot }}
      />
      <span className="font-medium" style={{ color: "var(--color-ink)" }}>
        {name}
      </span>
      <span className="font-mono text-[11px]" style={{ color: "var(--color-ink-muted)" }}>
        {rule}
      </span>
    </div>
  );
}

const DEFAULT_FILTERS: VehicleFilters = {
  product_type: "全部",
  status: "全部",
  vehicle_category: "全部",
  vehicle_type: "全部",
  stock_status: "全部",
  search: "",
};

export default function StockPage() {
  const [filters, setFilters] = usePersistentPageState<VehicleFilters>("stock.filters", DEFAULT_FILTERS);
  const [searchInput, setSearchInput] = usePersistentPageState("stock.searchInput", "");
  const [page, setPage] = usePersistentPageState("stock.page", 0);
  const [selectedVehicle, setSelectedVehicle] = useState<Vehicle | null>(null);

  const { data: brandsData = [] } = useBrands(filters.product_type ?? "全部");
  const { data: stats } = useStockStats();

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

        const leftTypeOrder = getVehicleTypeSortOrder(left);
        const rightTypeOrder = getVehicleTypeSortOrder(right);
        if (leftTypeOrder !== rightTypeOrder) {
          return leftTypeOrder - rightTypeOrder;
        }
      }

      return left.model_name.localeCompare(right.model_name, "zh-CN");
    });
  }, [vehicles]);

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

  const statCards: Array<{
    label: string;
    value: number | string;
    icon: ReactNode;
    tone: "ink" | "success" | "warning" | "danger";
  }> = [
    {
      label: "商品总数",
      value: stats?.total_models ?? "—",
      icon: <Package size={12} />,
      tone: "ink",
    },
    {
      label: "库存总量",
      value: stats?.total_stock ?? "—",
      icon: <Boxes size={12} />,
      tone: "success",
    },
    {
      label: "低库存商品数",
      value: stats?.low_stock_models ?? "—",
      icon: <AlertTriangle size={12} />,
      tone: "warning",
    },
    {
      label: "缺货商品数",
      value: stats?.out_of_stock_models ?? "—",
      icon: <XCircle size={12} />,
      tone: "danger",
    },
  ];

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header ---------------------------------------------- */}
      <header
        className="flex flex-col gap-3 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <h1 className="text-4xl tracking-tight">库存查看中心</h1>
        </div>
        <div
          className="hidden items-center gap-2 text-[11px] sm:flex"
          style={{ color: "var(--color-ink-subtle)" }}
        >
          <span className="kbd">⌘</span>
          <span className="kbd">K</span>
          <span>搜索</span>
        </div>
      </header>

      <div className="flex-1 overflow-auto">
        <div className="space-y-6 px-6 py-8 sm:px-10 lg:px-14">
          {/* Stats --------------------------------------------------- */}
          <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {statCards.map((card) => (
              <StatCard key={card.label} {...card} />
            ))}
          </section>

          {/* Filter bar ---------------------------------------------- */}
          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterSelect
                label="商品类型"
                value={filters.product_type ?? "全部"}
                options={["全部", ...PRODUCT_TYPES]}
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
                  options={["全部", ...VEHICLE_TYPES]}
                  onChange={(v) => {
                    setFilters((f) => ({ ...f, vehicle_type: v }));
                    setPage(0);
                  }}
                />
              )}
              <FilterSelect
                label="库存状态"
                value={filters.stock_status}
                options={STOCK_STATUSES}
                onChange={(v) => {
                  setFilters((f) => ({ ...f, stock_status: v }));
                  setPage(0);
                }}
              />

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
                    <TH align="center">当前库存</TH>
                    <TH align="center">
                      <span className="inline-flex items-center gap-1.5">
                        状态
                        <StockStatusHelp />
                      </span>
                    </TH>
                    <TH align="right">售价</TH>
                    <TH align="center">最后更新</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={9} className="py-20 text-center">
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
                        colSpan={9}
                        className="py-20 text-center text-[13px]"
                        style={{ color: "var(--color-ink-subtle)" }}
                      >
                        暂无匹配数据
                      </td>
                    </tr>
                  ) : (
                    pagedVehicles.map((v) => (
                      <StockRow key={v.id} vehicle={v} onOpenUnits={setSelectedVehicle} />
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

function StatCard({
  label,
  value,
  icon,
  tone,
}: {
  label: string;
  value: number | string;
  icon: ReactNode;
  tone: "ink" | "success" | "warning" | "danger";
}) {
  const color =
    tone === "success"
      ? "var(--color-success)"
      : tone === "warning"
        ? "hsl(35 85% 36%)"
        : tone === "danger"
          ? "var(--color-danger)"
          : "var(--color-ink)";
  return (
    <div className="card-flat p-5">
      <div className="flex items-center gap-1.5">
        <span style={{ color }}>{icon}</span>
        <p className="label-caps">{label}</p>
      </div>
      <p
        className="mt-3 font-display text-[32px] tabular-nums tracking-tight"
        style={{ color, lineHeight: 1 }}
      >
        {typeof value === "number" ? value.toLocaleString() : value}
      </p>
    </div>
  );
}

function StockRow({
  vehicle,
  onOpenUnits,
}: {
  vehicle: Vehicle;
  onOpenUnits: (vehicle: Vehicle) => void;
}) {
  const totalStock = getTotalStock(vehicle);
  const salePrice = getSalePrice(vehicle);
  const imgUrl = getDisplayImage(vehicle);
  const statusLabel = getStockStatusLabel(vehicle);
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
      ? vehicle.battery_spec ?? "—"
      : vehicle.compatible_model ?? "—";

  const stockColor =
    totalStock === 0
      ? "var(--color-danger)"
      : totalStock <= vehicle.stock_warning
        ? "hsl(35 85% 36%)"
        : "var(--color-ink)";

  const statusPillClass =
    statusLabel === "库存正常"
      ? "pill pill-success"
      : statusLabel === "低库存"
        ? "pill pill-warning"
        : statusLabel === "缺货"
          ? "pill pill-danger"
          : "pill";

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
      <td className="px-4 py-3 text-center">
        <span
          className="font-mono text-[18px] tabular-nums"
          style={{ color: stockColor, fontWeight: 500 }}
        >
          {totalStock}
        </span>
      </td>
      <td className="px-4 py-3 text-center">
        <span className={statusPillClass}>
          <span className="dot" />
          {statusLabel}
        </span>
      </td>
      <td
        className="px-4 py-3 text-right font-mono tabular-nums"
        style={{ color: "var(--color-ink)", fontWeight: 500 }}
      >
        {salePrice !== null ? `¥${formatPrice(salePrice)}` : "—"}
      </td>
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
          {value || "全部"}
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
                  {opt}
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
