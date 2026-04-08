"use client";

import { useState } from "react";
import { ArrowUpDown, Plus, AlertTriangle, Loader2 } from "lucide-react";
import { BrandTabs } from "@/components/inventory/BrandTabs";
import { FilterBar, SearchBar } from "@/components/inventory/FilterBar";
import { VehicleGrid } from "@/components/inventory/VehicleGrid";
import { VehicleDrawer } from "@/components/inventory/VehicleDrawer";
import { VehicleTypeOrderDialog } from "@/components/inventory/VehicleTypeOrderDialog";
import {
  useVehicles,
  useDeleteVehicle,
  useBrands,
  useVehicleTypeOrders,
  useUpdateVehicleTypeOrders,
} from "@/lib/hooks/useVehicles";
import { VEHICLE_TYPES } from "@/types/vehicle";
import type { Vehicle, VehicleFilters, VehicleTypeOrderItem } from "@/types/vehicle";
import { cn } from "@/lib/utils";

const DEFAULT_FILTERS: VehicleFilters = {
  brand: "全部",
  status: "全部",
  vehicle_category: "全部",
  vehicle_type: "全部",
  stock_status: "全部",
  search: "",
};

export default function InventoryPage() {
  const [activeBrand, setActiveBrand] = useState("全部");
  const [filters, setFilters] = useState<VehicleFilters>(DEFAULT_FILTERS);
  const [searchInput, setSearchInput] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingVehicle, setEditingVehicle] = useState<Vehicle | null>(null);
  const [deletingVehicle, setDeletingVehicle] = useState<Vehicle | null>(null);
  const [orderDialogOpen, setOrderDialogOpen] = useState(false);

  const deleteMutation = useDeleteVehicle();
  const { data: brandsData = [] } = useBrands();
  const { data: vehicleTypeOrders = [] } = useVehicleTypeOrders();
  const updateVehicleTypeOrdersMutation = useUpdateVehicleTypeOrders();

  const queryFilters = {
    ...filters,
    brand: activeBrand === "全部" ? undefined : activeBrand,
  };

  const { data, isLoading, isError } = useVehicles(queryFilters);
  const orderedVehicleTypes = vehicleTypeOrders.length > 0
    ? vehicleTypeOrders.map((item) => item.key)
    : VEHICLE_TYPES;

  function handleReset() {
    setFilters(DEFAULT_FILTERS);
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
        // 如果删完后该品牌不再存在，重置到"全部"
        const remaining = brandsData.filter((b) => b !== brand);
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
    <div className="flex flex-col h-full bg-gray-50">
      {/* ── 顶部工具栏 ── */}
      <header className="bg-white border-b border-gray-100 px-8 py-4 flex items-center justify-between gap-4 flex-shrink-0">
        <div className="min-w-0">
          <h1 className="text-lg font-semibold text-gray-900">商品管理</h1>
          <p className="text-sm text-gray-500 mt-1">
            管理车型、品牌与库存状态
          </p>
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          <button
            onClick={() => setOrderDialogOpen(true)}
            className="flex items-center gap-1.5 h-10 px-4 text-sm text-gray-600 bg-white border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors font-medium whitespace-nowrap"
          >
            <ArrowUpDown size={15} />
            分类排序
          </button>
          <button
            onClick={handleAddNew}
            className="flex items-center gap-1.5 h-10 px-4 text-sm text-white bg-blue-600 rounded-lg hover:bg-blue-700 transition-colors font-medium whitespace-nowrap"
          >
            <Plus size={15} />
            新增车辆
          </button>
        </div>
      </header>

      {/* ── 内容区 ── */}
      <div className="flex-1 overflow-auto">
        <div className="px-8 py-5 space-y-5">
          <section className="bg-white rounded-2xl border border-gray-100 px-6 py-5 shadow-sm shadow-gray-100/60 space-y-4">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div className="min-w-0 flex-1">
                <p className="text-xs font-medium text-gray-500 mb-2">
                  品牌筛选
                </p>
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
              />
            </div>
          </section>

          {/* 车型网格 */}
          {isLoading ? (
            <div className="flex items-center justify-center py-32">
              <div className="w-7 h-7 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
            </div>
          ) : isError ? (
            <div className="flex flex-col items-center justify-center py-32 text-gray-400 gap-2">
              <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <circle cx="12" cy="12" r="10" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" />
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
      />

      <VehicleTypeOrderDialog
        open={orderDialogOpen}
        items={vehicleTypeOrders}
        isSaving={updateVehicleTypeOrdersMutation.isPending}
        onClose={() => setOrderDialogOpen(false)}
        onSave={handleSaveVehicleTypeOrder}
      />

      {/* ── 删除确认弹窗 ── */}
      {deletingVehicle && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div
            className="absolute inset-0 bg-black/40 backdrop-blur-sm"
            onClick={() => !deleteMutation.isPending && setDeletingVehicle(null)}
          />
          <div className="relative bg-white rounded-2xl shadow-2xl w-[360px] p-6 flex flex-col gap-5">
            {/* 图标 + 标题 */}
            <div className="flex flex-col items-center gap-3 text-center">
              <div className="w-12 h-12 rounded-full bg-red-50 flex items-center justify-center">
                <AlertTriangle size={22} className="text-red-500" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-gray-900">确认删除车型？</h3>
                <p className="text-sm text-gray-500 mt-1.5 leading-relaxed">
                  即将删除&nbsp;
                  <span className="font-medium text-gray-800">
                    「{deletingVehicle.model_name}」
                  </span>
                  &nbsp;及其所有颜色款式，此操作不可撤销。
                </p>
              </div>
            </div>

            {/* 操作按钮 */}
            <div className="flex gap-3">
              <button
                onClick={() => setDeletingVehicle(null)}
                disabled={deleteMutation.isPending}
                className="flex-1 py-2.5 text-sm font-medium text-gray-700 border border-gray-200 rounded-xl hover:bg-gray-50 transition-colors disabled:opacity-50"
              >
                取消
              </button>
              <button
                onClick={handleConfirmDelete}
                disabled={deleteMutation.isPending}
                className={cn(
                  "flex-1 py-2.5 text-sm font-medium text-white bg-red-500 rounded-xl transition-colors",
                  deleteMutation.isPending
                    ? "opacity-60 cursor-not-allowed"
                    : "hover:bg-red-600"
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
      )}
    </div>
  );
}
