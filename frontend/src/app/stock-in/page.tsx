"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  ArchiveX,
  Boxes,
  CalendarRange,
  FileDown,
  Loader2,
  NotebookPen,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { StockInOrderDialog, type DialogPayload } from "@/components/stock-in/StockInOrderDialog";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import {
  useConfirmExistingStockInOrder,
  useConfirmNewStockInOrder,
  useCreateStockInDraft,
  useDeleteStockInDraft,
  useStockInMeta,
  useStockInOrder,
  useStockInOrders,
  useStockInStats,
  useUpdateStockInDraft,
  useVoidStockInOrder,
} from "@/lib/hooks/useStockInOrders";
import { useVehicles } from "@/lib/hooks/useVehicles";
import { cn, formatPrice } from "@/lib/utils";
import type { Vehicle } from "@/types/vehicle";
import type {
  StockInMeta,
  StockInOrderDetail,
  StockInOrderSummary,
  StockInOrderStatus,
  StockInProductOption,
} from "@/types/stock-in";

const PAGE_SIZE = 10;

function todayString() {
  return new Date().toISOString().slice(0, 10);
}

function firstDayOfMonthString() {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10);
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function getStatusStyle(status: StockInOrderStatus) {
  if (status === "已入库") return "bg-green-50 text-green-700 border-green-200";
  if (status === "已作废") return "bg-red-50 text-red-600 border-red-200";
  return "bg-gray-100 text-gray-600 border-gray-200";
}

function buildProductOptionsFromVehicles(vehicles: Vehicle[]): StockInProductOption[] {
  return vehicles.flatMap((vehicle) => {
    if (vehicle.skus.length === 0) {
      const missingSkuOption: StockInProductOption = {
        sku_id: `missing-sku:${vehicle.id}`,
        vehicle_id: vehicle.id,
        label: vehicle.model_name,
        brand: vehicle.brand,
        model_name: vehicle.model_name,
        vehicle_category: vehicle.vehicle_category,
        vehicle_type: vehicle.vehicle_type,
        battery_spec: vehicle.battery_spec,
        color: null,
        current_stock: 0,
        default_unit_cost: vehicle.cost_price,
        available: false,
        unavailable_reason: "该车型未配置 SKU",
      };
      return [missingSkuOption];
    }

    return vehicle.skus.map<StockInProductOption>((sku) => ({
      sku_id: sku.id,
      vehicle_id: vehicle.id,
      label: sku.color ? `${vehicle.model_name} · ${sku.color}` : vehicle.model_name,
      brand: vehicle.brand,
      model_name: vehicle.model_name,
      vehicle_category: vehicle.vehicle_category,
      vehicle_type: vehicle.vehicle_type,
      battery_spec: vehicle.battery_spec,
      color: sku.color,
      current_stock: sku.stock,
      default_unit_cost: vehicle.cost_price,
      available: true,
      unavailable_reason: null,
    }));
  });
}

type DialogState =
  | { open: false; mode: "create"; orderId: null }
  | { open: true; mode: "create" | "edit" | "view"; orderId: string | null };

type ActionState =
  | { type: "delete"; order: StockInOrderSummary }
  | { type: "void"; order: StockInOrderSummary }
  | null;

export default function StockInPage() {
  const [filters, setFilters] = useState({
    status: "全部",
    supplier_name: "全部",
    search: "",
    start_date: firstDayOfMonthString(),
    end_date: todayString(),
  });
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);
  const [dialog, setDialog] = useState<DialogState>({ open: false, mode: "create", orderId: null });
  const [actionState, setActionState] = useState<ActionState>(null);
  const [dialogSeed, setDialogSeed] = useState<StockInOrderDetail | null>(null);

  const { data: stats } = useStockInStats();
  const { data: meta } = useStockInMeta();
  const { data: vehiclesData } = useVehicles({});
  const { data: listData, isLoading } = useStockInOrders({
    ...filters,
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE,
  });
  const detailQuery = useStockInOrder(dialog.open && dialog.orderId ? dialog.orderId : null);

  const createDraftMutation = useCreateStockInDraft();
  const updateDraftMutation = useUpdateStockInDraft();
  const confirmNewMutation = useConfirmNewStockInOrder();
  const confirmExistingMutation = useConfirmExistingStockInOrder();
  const deleteDraftMutation = useDeleteStockInDraft();
  const voidMutation = useVoidStockInOrder();

  const total = listData?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const rows = listData?.items ?? [];
  const productOptions = useMemo(
    () => buildProductOptionsFromVehicles(vehiclesData?.items ?? []),
    [vehiclesData?.items]
  );
  const dialogMeta = useMemo(
    (): StockInMeta => ({
      suppliers: meta?.suppliers ?? [],
      handlers: meta?.handlers ?? [],
      warehouses: meta?.warehouses?.length ? meta.warehouses : ["主仓库"],
      product_options: productOptions.length > 0 ? productOptions : meta?.product_options ?? [],
    }),
    [meta, productOptions]
  );
  const dialogOrder =
    dialog.open && dialog.orderId
      ? detailQuery.data ?? (dialogSeed?.id === dialog.orderId ? dialogSeed : null)
      : null;
  const dialogBusy =
    createDraftMutation.isPending ||
    updateDraftMutation.isPending ||
    confirmNewMutation.isPending ||
    confirmExistingMutation.isPending;

  function updateFilters(partial: Partial<typeof filters>) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  function handleSearch() {
    updateFilters({ search: searchInput.trim() });
  }

  function handleReset() {
    setSearchInput("");
    setFilters({
      status: "全部",
      supplier_name: "全部",
      search: "",
      start_date: firstDayOfMonthString(),
      end_date: todayString(),
    });
    setPage(0);
  }

  function handleOpenCreate() {
    setDialogSeed(null);
    setDialog({ open: true, mode: "create", orderId: null });
  }

  function handleOpenExisting(mode: "edit" | "view", orderId: string) {
    setDialogSeed(null);
    setDialog({ open: true, mode, orderId });
  }

  function handleCloseDialog() {
    setDialogSeed(null);
    setDialog({ open: false, mode: "create", orderId: null });
  }

  async function handleSaveDraft(payload: DialogPayload) {
    if (dialog.mode === "edit" && dialog.orderId) {
      const detail = await updateDraftMutation.mutateAsync({ id: dialog.orderId, payload });
      setDialogSeed(detail);
      return detail;
    }
    const detail = await createDraftMutation.mutateAsync(payload);
    setDialogSeed(detail);
    setDialog({ open: true, mode: "edit", orderId: detail.id });
    return detail;
  }

  async function handleConfirm(payload: DialogPayload) {
    if (dialog.mode === "edit" && dialog.orderId) {
      const detail = await confirmExistingMutation.mutateAsync({ id: dialog.orderId, payload });
      handleCloseDialog();
      return detail;
    }
    const detail = await confirmNewMutation.mutateAsync(payload);
    handleCloseDialog();
    return detail;
  }

  async function handleActionConfirm() {
    if (!actionState) return;
    if (actionState.type === "delete") {
      await deleteDraftMutation.mutateAsync(actionState.order.id);
    } else {
      await voidMutation.mutateAsync(actionState.order.id);
    }
    setActionState(null);
  }

  function exportCurrentPage() {
    if (rows.length === 0) return;
    const csv = [
      ["入库单号", "供应商", "商品种类数", "总数量", "总金额", "状态", "入库时间"].join(","),
      ...rows.map((row) =>
        [
          row.order_no,
          row.supplier_name ?? "",
          row.total_vehicle_types,
          row.total_quantity,
          row.total_amount,
          row.status,
          formatDateTime(row.inbound_at),
        ]
          .map((cell) => `"${String(cell).replace(/"/g, '""')}"`)
          .join(",")
      ),
    ].join("\n");
    const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `stock-in-page-${page + 1}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex h-14 flex-shrink-0 items-center justify-between border-b border-gray-100 bg-white px-8">
        <h1 className="text-sm font-semibold text-gray-900">入库</h1>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={exportCurrentPage}
            disabled={rows.length === 0}
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-50"
          >
            <FileDown size={15} />
            导出当前页
          </button>
          <button
            onClick={handleOpenCreate}
            className="inline-flex h-10 items-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700"
          >
            <Plus size={15} />
            新建入库单
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-8 py-5">
        <div className="space-y-5">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard
              icon={<CalendarRange size={18} />}
              label="今日已入库单"
              value={String(stats?.today_confirmed_count ?? "—")}
              tone="blue"
            />
            <StatCard
              icon={<Boxes size={18} />}
              label="本月累计入库数量"
              value={String(stats?.month_confirmed_quantity ?? "—")}
              tone="green"
            />
            <StatCard
              icon={<NotebookPen size={18} />}
              label="当前草稿单"
              value={String(stats?.draft_count ?? "—")}
              tone="amber"
            />
            <StatCard
              icon={<ArchiveX size={18} />}
              label="本月累计入库金额"
              value={stats ? `¥${formatPrice(stats.month_confirmed_amount)}` : "—"}
              tone="rose"
            />
          </section>

          <section className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "草稿", "已入库", "已作废"].map((item) => ({
                    value: item,
                    label: item,
                  }))}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="供应商">
                <PortalDropdown
                  value={filters.supplier_name}
                  onChange={(value) => updateFilters({ supplier_name: value })}
                  options={["全部", ...(meta?.suppliers ?? [])].map((item) => ({
                    value: item,
                    label: item,
                  }))}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="开始日期">
                <input
                  type="date"
                  value={filters.start_date}
                  onChange={(e) => updateFilters({ start_date: e.target.value })}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="结束日期">
                <input
                  type="date"
                  value={filters.end_date}
                  onChange={(e) => updateFilters({ end_date: e.target.value })}
                  className={filterClassName}
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder="搜索单号或供应商"
                    className={cn(filterClassName, "pl-9")}
                  />
                </div>
              </FilterField>
              <button
                onClick={handleSearch}
                className="h-10 rounded-lg bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700"
              >
                查询
              </button>
              <button
                onClick={handleReset}
                className="h-10 rounded-lg border border-gray-200 px-4 text-sm font-medium text-gray-600 hover:bg-gray-50"
              >
                重置
              </button>
            </div>
          </section>

          <section className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm shadow-gray-100/60">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px] text-sm">
                <thead>
                  <tr className="bg-gray-50 text-xs text-gray-500">
                    <th className="px-4 py-3 text-left font-medium">入库单号</th>
                    <th className="px-4 py-3 text-left font-medium">供应商</th>
                    <th className="px-4 py-3 text-center font-medium">商品种类数</th>
                    <th className="px-4 py-3 text-center font-medium">总数量</th>
                    <th className="px-4 py-3 text-right font-medium">总金额</th>
                    <th className="px-4 py-3 text-center font-medium">状态</th>
                    <th className="px-4 py-3 text-left font-medium">入库时间</th>
                    <th className="px-4 py-3 text-right font-medium">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={8} className="py-20 text-center text-gray-400">
                        <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
                      </td>
                    </tr>
                  ) : rows.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="py-20 text-center text-sm text-gray-400">
                        暂无匹配的入库单
                      </td>
                    </tr>
                  ) : (
                    rows.map((row) => (
                      <tr key={row.id} className="border-t border-gray-100">
                        <td className="px-4 py-4 font-medium text-blue-700">{row.order_no}</td>
                        <td className="px-4 py-4 text-gray-700">{row.supplier_name ?? "—"}</td>
                        <td className="px-4 py-4 text-center text-gray-700">{row.total_vehicle_types}</td>
                        <td className="px-4 py-4 text-center text-gray-700">{row.total_quantity}</td>
                        <td className="px-4 py-4 text-right font-medium text-gray-900">
                          ¥{formatPrice(row.total_amount)}
                        </td>
                        <td className="px-4 py-4 text-center">
                          <span className={cn("inline-flex rounded-full border px-3 py-1 text-xs font-medium", getStatusStyle(row.status))}>
                            {row.status}
                          </span>
                        </td>
                        <td className="px-4 py-4 text-gray-600">{formatDateTime(row.confirmed_at ?? row.inbound_at)}</td>
                        <td className="px-4 py-4">
                          <div className="flex justify-end gap-3 text-sm font-medium">
                            {row.status === "草稿" ? (
                              <>
                                <button onClick={() => handleOpenExisting("edit", row.id)} className="text-blue-600 hover:text-blue-700">
                                  编辑
                                </button>
                                <button onClick={() => setActionState({ type: "delete", order: row })} className="text-red-500 hover:text-red-600">
                                  删除
                                </button>
                              </>
                            ) : (
                              <>
                                <button onClick={() => handleOpenExisting("view", row.id)} className="text-blue-600 hover:text-blue-700">
                                  详情
                                </button>
                                {row.status === "已入库" && (
                                  <button onClick={() => setActionState({ type: "void", order: row })} className="text-red-500 hover:text-red-600">
                                    作废
                                  </button>
                                )}
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {total > 0 && (
              <div className="flex items-center justify-between border-t border-gray-100 px-4 py-3 text-xs text-gray-500">
                <span>
                  显示 {page * PAGE_SIZE + 1} 到 {Math.min((page + 1) * PAGE_SIZE, total)}，共 {total} 条记录
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((prev) => Math.max(0, prev - 1))}
                    disabled={page === 0}
                    className="h-8 rounded-lg border border-gray-200 px-3 disabled:opacity-40"
                  >
                    上一页
                  </button>
                  <span>
                    {page + 1} / {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((prev) => Math.min(totalPages - 1, prev + 1))}
                    disabled={page >= totalPages - 1}
                    className="h-8 rounded-lg border border-gray-200 px-3 disabled:opacity-40"
                  >
                    下一页
                  </button>
                </div>
              </div>
            )}
          </section>
        </div>
      </div>

      {dialog.open && dialog.orderId && detailQuery.isLoading && !dialogOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30">
          <div className="rounded-2xl bg-white px-6 py-5 shadow-xl">
            <div className="flex items-center gap-3 text-sm text-gray-600">
              <Loader2 size={16} className="animate-spin" />
              加载入库单详情...
            </div>
          </div>
        </div>
      )}

      {dialog.open && (!dialog.orderId || dialogOrder) && (
        <StockInOrderDialog
          open={dialog.open}
          mode={dialog.mode}
          order={dialogOrder}
          meta={dialogMeta}
          busy={dialogBusy}
          onClose={handleCloseDialog}
          onSaveDraft={handleSaveDraft}
          onConfirm={handleConfirm}
        />
      )}

      {actionState && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center px-4">
          <div className="absolute inset-0 bg-black/40" onClick={() => setActionState(null)} />
          <div className="relative w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-500">
              {actionState.type === "delete" ? <Trash2 size={20} /> : <ArchiveX size={20} />}
            </div>
            <h3 className="text-center text-lg font-semibold text-gray-900">
              {actionState.type === "delete" ? "删除草稿单？" : "作废已入库单？"}
            </h3>
            <p className="mt-3 text-center text-sm leading-6 text-gray-500">
              {actionState.type === "delete"
                ? "草稿删除后无法恢复，但不会影响库存。"
                : "作废会回滚该单据曾增加的库存；如果当前库存已不足，系统会阻止作废。"}
            </p>
            <div className="mt-2 rounded-xl bg-gray-50 px-4 py-3 text-sm text-gray-700">
              单号：<span className="font-medium text-gray-900">{actionState.order.order_no}</span>
            </div>
            <div className="mt-6 flex gap-3">
              <button
                onClick={() => setActionState(null)}
                className="h-11 flex-1 rounded-xl border border-gray-200 text-sm font-medium text-gray-700 hover:bg-gray-50"
              >
                取消
              </button>
              <button
                onClick={() => void handleActionConfirm()}
                disabled={deleteDraftMutation.isPending || voidMutation.isPending}
                className="h-11 flex-1 rounded-xl bg-red-500 text-sm font-medium text-white hover:bg-red-600 disabled:opacity-60"
              >
                {deleteDraftMutation.isPending || voidMutation.isPending ? "处理中..." : "确认"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function FilterField({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </label>
  );
}

function StatCard({
  icon,
  label,
  value,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  tone: "blue" | "green" | "amber" | "rose";
}) {
  const toneMap = {
    blue: "bg-blue-50 text-blue-600",
    green: "bg-green-50 text-green-600",
    amber: "bg-amber-50 text-amber-600",
    rose: "bg-rose-50 text-rose-600",
  };

  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm shadow-gray-100/60">
      <div className={cn("mb-4 flex h-11 w-11 items-center justify-center rounded-xl", toneMap[tone])}>
        {icon}
      </div>
      <p className="text-xs text-gray-400">{label}</p>
      <p className="mt-1 text-2xl font-bold text-gray-900">{value}</p>
    </div>
  );
}

function QuickLinkCard({
  href,
  title,
  description,
}: {
  href: string;
  title: string;
  description: string;
}) {
  return (
    <Link
      href={href}
      className="rounded-2xl border border-gray-100 bg-white px-5 py-4 shadow-sm shadow-gray-100/60 transition hover:border-blue-200 hover:bg-blue-50/30"
    >
      <div className="text-sm font-semibold text-gray-900">{title}</div>
      <div className="mt-2 text-xs leading-5 text-gray-500">{description}</div>
    </Link>
  );
}

const filterClassName =
  "h-10 rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-900 outline-none transition-colors focus:border-blue-400 focus:ring-2 focus:ring-blue-500/20";
