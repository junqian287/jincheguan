"use client";

import { useMemo, useState } from "react";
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
import { cn } from "@/shared/lib/utils";

interface ProductManagementPageProps {
  productType: ProductType;
  title: string;
  addButtonLabel: string;
  showVehicleTypeOrder?: boolean;
}

function buildDefaultFilters(productType: ProductType): VehicleFilters {
  return {
    product_type: productType,
    brand: "全部",
    status: "全部",
    vehicle_category: "全部",
    vehicle_type: "全部",
    stock_status: "全部",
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
  const [activeBrand, setActiveBrand] = useState("全部");
  const [filters, setFilters] = useState<VehicleFilters>(defaultFilters);
  const [searchInput, setSearchInput] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingVehicle, setEditingVehicle] = useState<Vehicle | null>(null);
  const [deletingVehicle, setDeletingVehicle] = useState<Vehicle | null>(null);
  const [orderDialogOpen, setOrderDialogOpen] = useState(false);

  const deleteMutation = useDeleteVehicle();
  const { data: brandsData = [] } = useBrands(productType);
  const { data: vehicleTypeOrders = [] } = useVehicleTypeOrders();
  const updateVehicleTypeOrdersMutation = useUpdateVehicleTypeOrders();

  const queryFilters = {
    ...filters,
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
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex h-14 flex-shrink-0 items-center justify-between gap-4 border-b border-gray-100 bg-white px-8">
        <h1 className="text-sm font-semibold text-gray-900">{title}</h1>
        <div className="flex flex-shrink-0 items-center gap-2">
          {showVehicleTypeOrder ? (
            <button
              onClick={() => setOrderDialogOpen(true)}
              className="flex h-10 items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-4 text-sm font-medium text-gray-600 transition-colors hover:bg-gray-50 whitespace-nowrap"
            >
              <ArrowUpDown size={15} />
              整车分类排序
            </button>
          ) : null}
          <button
            onClick={handleAddNew}
            className="flex h-10 items-center gap-1.5 rounded-lg bg-blue-600 px-4 text-sm font-medium text-white transition-colors hover:bg-blue-700 whitespace-nowrap"
          >
            <Plus size={15} />
            {addButtonLabel}
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto">
        <div className="space-y-5 px-8 py-5">
          <section className="space-y-4 rounded-2xl border border-gray-100 bg-white px-6 py-5 shadow-sm shadow-gray-100/60">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div className="min-w-0 flex-1">
                <p className="mb-2 text-xs font-medium text-gray-500">品牌筛选</p>
                <BrandTabs brands={brandsData} active={activeBrand} onChange={setActiveBrand} />
              </div>
              <div className="w-full lg:w-auto lg:flex-shrink-0">
                <SearchBar
                  value={searchInput}
                  onChange={setSearchInput}
                  onSearch={handleSearch}
                />
              </div>
            </div>

            <div className="border-t border-gray-100 pt-4">
              <FilterBar
                filters={filters}
                onChange={(partial) => setFilters((prev) => ({ ...prev, ...partial }))}
                onReset={handleReset}
                vehicleTypes={orderedVehicleTypes}
                hideProductTypeFilter
              />
            </div>
          </section>

          {isLoading ? (
            <div className="flex items-center justify-center py-32">
              <div className="h-7 w-7 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
            </div>
          ) : isError ? (
            <div className="flex flex-col items-center justify-center gap-2 py-32 text-gray-400">
              <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <p className="text-sm">加载失败，请检查后端服务是否运行</p>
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
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div
            className="absolute inset-0 bg-black/40 backdrop-blur-sm"
            onClick={() => !deleteMutation.isPending && setDeletingVehicle(null)}
          />
          <div className="relative flex w-[360px] flex-col gap-5 rounded-2xl bg-white p-6 shadow-2xl">
            <div className="flex flex-col items-center gap-3 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-red-50">
                <AlertTriangle size={22} className="text-red-500" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-gray-900">确认删除商品？</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-gray-500">
                  即将删除
                  <span className="font-medium text-gray-800"> 「{deletingVehicle.model_name}」 </span>
                  及其关联规格，此操作不可撤销。
                </p>
              </div>
            </div>

            <div className="flex gap-3">
              <button
                onClick={() => setDeletingVehicle(null)}
                disabled={deleteMutation.isPending}
                className="flex-1 rounded-xl border border-gray-200 py-2.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50 disabled:opacity-50"
              >
                取消
              </button>
              <button
                onClick={handleConfirmDelete}
                disabled={deleteMutation.isPending}
                className={cn(
                  "flex-1 rounded-xl bg-red-500 py-2.5 text-sm font-medium text-white transition-colors",
                  deleteMutation.isPending ? "cursor-not-allowed opacity-60" : "hover:bg-red-600"
                )}
              >
                {deleteMutation.isPending ? (
                  <span className="flex items-center justify-center gap-2">
                    <Loader2 size={14} className="animate-spin" />
                    删除中...
                  </span>
                ) : "确认删除"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
