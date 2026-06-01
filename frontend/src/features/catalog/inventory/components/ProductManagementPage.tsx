"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowUpDown, Plus, AlertTriangle, Loader2 } from "lucide-react";
import { BrandTabs } from "@/features/catalog/inventory/components/BrandTabs";
import { FilterBar, SearchBar } from "@/features/catalog/inventory/components/FilterBar";
import { VehicleGrid } from "@/features/catalog/inventory/components/VehicleGrid";
import { VehicleDrawer } from "@/features/catalog/inventory/components/VehicleDrawer";
import { VehicleTypeOrderDialog } from "@/features/catalog/inventory/components/VehicleTypeOrderDialog";
import {
  useVehicles,
  useDeleteVehicle,
  useBrands,
  useVehicleTypeOrders,
  useUpdateVehicleTypeOrders,
} from "@/features/catalog/inventory/hooks/useVehicles";
import { VEHICLE_TYPES } from "@/features/catalog/inventory/types/vehicle";
import type { ProductType, Vehicle, VehicleFilters, VehicleTypeOrderItem } from "@/features/catalog/inventory/types/vehicle";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { cn } from "@/shared/lib/utils";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";

interface ProductManagementPageProps {
  productType: ProductType;
  title: string;
  addButtonLabel: string;
  showVehicleTypeOrder?: boolean;
}

type ProductManagementFilters = Omit<VehicleFilters, "stock_status"> & {
  stock_status?: string;
};

function stripStockStatus(filters: ProductManagementFilters): Omit<VehicleFilters, "stock_status"> {
  const next = { ...filters };
  delete next.stock_status;
  return next;
}

function buildDefaultFilters(productType: ProductType): Omit<VehicleFilters, "stock_status"> {
  return {
    product_type: productType,
    brand: "全部",
    status: "全部",
    vehicle_category: "全部",
    vehicle_type: "全部",
    search: "",
  };
}

export function ProductManagementPage({
  productType,
  title,
  addButtonLabel,
  showVehicleTypeOrder = false,
}: ProductManagementPageProps) {
  const defaultFilters = useMemo(() => buildDefaultFilters(productType), [productType]);
  const stateKey = `product-management.${productType}`;
  const [activeBrand, setActiveBrand] = usePersistentPageState(`${stateKey}.activeBrand`, "全部");
  const [filters, setFilters] = usePersistentPageState<ProductManagementFilters>(
    `${stateKey}.filters`,
    defaultFilters
  );
  const [searchInput, setSearchInput] = usePersistentPageState(`${stateKey}.searchInput`, "");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingVehicle, setEditingVehicle] = useState<Vehicle | null>(null);
  const [deletingVehicle, setDeletingVehicle] = useState<Vehicle | null>(null);
  const [orderDialogOpen, setOrderDialogOpen] = useState(false);

  const deleteMutation = useDeleteVehicle();
  const { data: brandsData = [] } = useBrands(productType);
  const { data: vehicleTypeOrders = [] } = useVehicleTypeOrders();
  const updateVehicleTypeOrdersMutation = useUpdateVehicleTypeOrders();

  const productFilters = useMemo(() => stripStockStatus(filters), [filters]);
  const assistantContextVehicle = drawerOpen ? editingVehicle : deletingVehicle;

  useEffect(() => {
    if (!("stock_status" in filters)) return;
    setFilters(stripStockStatus(filters));
  }, [filters, setFilters]);

  useEffect(() => {
    if (!assistantContextVehicle) return undefined;

    return setAssistantPageContextOverride({
      resource_type: "product",
      resource_id: assistantContextVehicle.id,
      filters: {
        product_id: assistantContextVehicle.id,
        vehicle_id: assistantContextVehicle.id,
        product_name: assistantContextVehicle.model_name,
        model_name: assistantContextVehicle.model_name,
        vehicle_name: assistantContextVehicle.model_name,
        brand: assistantContextVehicle.brand,
        product_type: assistantContextVehicle.product_type,
      },
    });
  }, [assistantContextVehicle]);

  const queryFilters = {
    ...productFilters,
    product_type: productType,
    brand: activeBrand === "全部" ? undefined : activeBrand,
  };

  const { data, isLoading, isError } = useVehicles(queryFilters);
  const orderedVehicleTypes = vehicleTypeOrders.length > 0
    ? vehicleTypeOrders.map((item) => item.key)
    : VEHICLE_TYPES;

  function handleReset() {
    setFilters(buildDefaultFilters(productType));
    setSearchInput("");
  }

  function handleSearch() {
    setFilters((prev) => ({ ...prev, search: searchInput }));
  }

  function handleAddNew() {
    setEditingVehicle(null);
    setDrawerOpen(true);
  }

  function handleEdit(vehicle: Vehicle) {
    setEditingVehicle(vehicle);
    setDrawerOpen(true);
  }

  function handleDelete(vehicle: Vehicle) {
    setDeletingVehicle(vehicle);
  }

  function handleConfirmDelete() {
    if (!deletingVehicle) return;
    const brand = deletingVehicle.brand;
    deleteMutation.mutate(deletingVehicle.id, {
      onSuccess: () => {
        const remaining = brandsData.filter((item) => item !== brand);
        if (activeBrand === brand && !remaining.includes(brand)) {
          setActiveBrand("全部");
        }
      },
      onSettled: () => setDeletingVehicle(null),
    });
  }

  function handleDrawerClose() {
    setDrawerOpen(false);
    setEditingVehicle(null);
  }

  function handleSaveVehicleTypeOrder(items: VehicleTypeOrderItem[]) {
    updateVehicleTypeOrdersMutation.mutate(
      items.map((item, index) => ({ key: item.key, sort_order: index })),
      { onSuccess: () => setOrderDialogOpen(false) }
    );
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <h1 className="text-4xl tracking-tight">{title}</h1>
        </div>
        <div className="flex flex-shrink-0 flex-wrap items-center gap-2">
          {showVehicleTypeOrder ? (
            <button onClick={() => setOrderDialogOpen(true)} className="btn-outline">
              <ArrowUpDown size={14} />
              整车分类排序
            </button>
          ) : null}
          <button onClick={handleAddNew} className="btn-ink">
            <Plus size={14} />
            {addButtonLabel}
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto">
        <div className="space-y-6 px-6 py-8 sm:px-10 lg:px-14">
          <section className="card-flat space-y-5 px-6 py-5">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div className="min-w-0 flex-1">
                <p className="label-caps mb-2.5">品牌筛选</p>
                <BrandTabs brands={brandsData} active={activeBrand} onChange={setActiveBrand} />
              </div>
              <div className="w-full lg:w-auto lg:flex-shrink-0">
                <SearchBar value={searchInput} onChange={setSearchInput} onSearch={handleSearch} />
              </div>
            </div>

            <div className="pt-5" style={{ borderTop: "1px solid var(--color-hairline)" }}>
              <FilterBar
                filters={productFilters}
                onChange={(partial) => setFilters((prev) => ({ ...prev, ...partial }))}
                onReset={handleReset}
                vehicleTypes={orderedVehicleTypes}
                hideProductTypeFilter
              />
            </div>
          </section>

          {isLoading ? (
            <div className="flex items-center justify-center py-32">
              <Loader2 size={22} className="animate-spin" style={{ color: "var(--color-ink-faint)" }} />
            </div>
          ) : isError ? (
            <div
              className="card-flat flex flex-col items-center justify-center gap-3 py-24"
              style={{ color: "var(--color-ink-muted)" }}
            >
              <div
                className="flex h-10 w-10 items-center justify-center"
                style={{ borderRadius: "var(--radius-md)", backgroundColor: "var(--color-danger-wash)", color: "var(--color-danger)" }}
              >
                <AlertTriangle size={18} />
              </div>
              <p className="text-[13px]">请检查后端服务是否运行</p>
            </div>
          ) : (
            <VehicleGrid
              vehicles={data?.items ?? []}
              onEdit={handleEdit}
              onDelete={handleDelete}
              vehicleTypes={orderedVehicleTypes}
            />
          )}
        </div>
      </div>

      <VehicleDrawer
        open={drawerOpen}
        onClose={handleDrawerClose}
        vehicle={editingVehicle}
        vehicleTypes={orderedVehicleTypes}
        defaultProductType={productType}
        lockProductType
      />

      {showVehicleTypeOrder ? (
        <VehicleTypeOrderDialog
          open={orderDialogOpen}
          items={vehicleTypeOrders}
          isSaving={updateVehicleTypeOrdersMutation.isPending}
          onClose={() => setOrderDialogOpen(false)}
          onSave={handleSaveVehicleTypeOrder}
        />
      ) : null}

      {deletingVehicle ? (
        <div className="fixed inset-0 z-[60] overflow-y-auto px-4 py-6 animate-fade-in">
          <div
            className="absolute inset-0"
            style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
            onClick={() => !deleteMutation.isPending && setDeletingVehicle(null)}
          />
          <div className="relative flex min-h-full items-center justify-center">
            <div
              className="card-editorial relative w-full max-w-md p-7 animate-fade-in-up"
              style={{ borderRadius: "var(--radius-2xl)" }}
            >
              <div
                className="mx-auto mb-4 flex h-11 w-11 items-center justify-center"
                style={{
                  borderRadius: "var(--radius-md)",
                  backgroundColor: "var(--color-danger-wash)",
                  color: "var(--color-danger)",
                }}
              >
                <AlertTriangle size={18} />
              </div>
              <h3 className="text-center font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                确认删除商品？
              </h3>
              <p className="mt-2 text-center text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                即将删除
                <span className="mx-1 font-mono" style={{ color: "var(--color-ink)" }}>
                  「{deletingVehicle.model_name}」
                </span>
                及其关联规格，此操作不可撤销。
              </p>
              <div className="mt-6 flex gap-3">
                <button
                  onClick={() => setDeletingVehicle(null)}
                  disabled={deleteMutation.isPending}
                  className="btn-outline flex-1 justify-center disabled:opacity-50"
                >
                  取消
                </button>
                <button
                  onClick={handleConfirmDelete}
                  disabled={deleteMutation.isPending}
                  className={cn("btn-ink flex-1 justify-center", deleteMutation.isPending && "opacity-60 cursor-not-allowed")}
                  style={{ backgroundColor: "var(--color-danger)", borderColor: "var(--color-danger)" }}
                >
                  {deleteMutation.isPending ? (
                    <>
                      <Loader2 size={14} className="animate-spin" />
                      删除中...
                    </>
                  ) : (
                    "确认删除"
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
