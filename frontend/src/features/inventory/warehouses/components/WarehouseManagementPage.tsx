"use client";

import { useEffect, useMemo, useState, type ComponentType, type ReactNode } from "react";
import {
  Loader2,
  MapPinHouse,
  Pencil,
  Plus,
  Search,
  Trash2,
  Warehouse as WarehouseIcon,
  X,
} from "lucide-react";
import { useAuth } from "@/shared/auth";
import { PortalDropdown } from "@/shared/ui";
import {
  useCreateWarehouse,
  useDeleteWarehouse,
  useUpdateWarehouse,
  useWarehouses,
} from "@/features/inventory/warehouses/hooks/useWarehouses";
import { hasPermission } from "@/shared/auth/permissions";
import type { Warehouse, WarehousePayload, WarehouseStatus } from "@/features/inventory/warehouses/types/warehouse";

const WAREHOUSE_STATUSES: WarehouseStatus[] = ["启用", "停用"];

type WarehouseDialogState =
  | { open: false; warehouse: null }
  | { open: true; warehouse: Warehouse | null };

export default function WarehouseManagementPage() {
  const { user } = useAuth();
  const canManageWarehouses = hasPermission(user, "warehouses.manage");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<WarehouseDialogState>({ open: false, warehouse: null });

  const { data, isLoading } = useWarehouses(search, canManageWarehouses);
  const createWarehouseMutation = useCreateWarehouse();
  const updateWarehouseMutation = useUpdateWarehouse();
  const deleteWarehouseMutation = useDeleteWarehouse();

  const warehouses = useMemo(() => data?.items ?? [], [data]);
  const stats = useMemo(
    () => ({
      total: warehouses.length,
      enabled: warehouses.filter((item) => item.status === "启用").length,
      defaultWarehouse: warehouses.find((item) => item.is_default)?.name ?? "—",
    }),
    [warehouses]
  );

  async function handleSubmit(payload: WarehousePayload) {
    if (dialog.warehouse) {
      await updateWarehouseMutation.mutateAsync({ id: dialog.warehouse.id, payload });
    } else {
      await createWarehouseMutation.mutateAsync(payload);
    }
    setDialog({ open: false, warehouse: null });
  }

  async function handleDelete(warehouse: Warehouse) {
    if (!window.confirm(`确认删除仓库“${warehouse.name}”吗？`)) return;
    await deleteWarehouseMutation.mutateAsync(warehouse.id);
  }

  if (!canManageWarehouses) {
    return (
      <div className="flex h-full items-center justify-center bg-gray-50 px-8">
        <div className="rounded-2xl border border-amber-200 bg-white px-8 py-10 text-center">
          <div className="text-base font-semibold text-gray-900">无权限访问存货仓库</div>
          <div className="mt-2 text-sm text-gray-500">当前角色没有维护仓库基础资料的权限。</div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
        <div>
          <h1 className="text-sm font-semibold text-gray-900">存货仓库</h1>
          <div className="mt-1 text-xs text-gray-500">维护主仓库、分仓库、北京仓、上海仓等实际业务仓库。</div>
        </div>
        <button
          onClick={() => setDialog({ open: true, warehouse: null })}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700"
        >
          <Plus size={16} />
          新建仓库
        </button>
      </header>

      <div className="flex-1 overflow-auto px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
        <div className="grid gap-4 md:grid-cols-3">
          <StatCard icon={WarehouseIcon} label="仓库总数" value={String(stats.total)} />
          <StatCard icon={MapPinHouse} label="启用仓库" value={String(stats.enabled)} />
          <StatCard icon={WarehouseIcon} label="默认仓库" value={stats.defaultWarehouse} />
        </div>

        <div className="mt-5 rounded-2xl border border-gray-100 bg-white p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-gray-500">搜索仓库</label>
              <div className="relative">
                <Search
                  size={14}
                  className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"
                />
                <input
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && setSearch(searchInput.trim())}
                  placeholder="名称 / 联系人 / 电话 / 地址"
                  className="h-10 w-full rounded-xl border border-gray-200 pl-9 pr-3 text-sm sm:w-80"
                />
              </div>
            </div>
            <button
              onClick={() => setSearch(searchInput.trim())}
              className="rounded-xl bg-gray-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-black"
            >
              搜索
            </button>
          </div>
        </div>

        <div className="mt-5 overflow-hidden rounded-2xl border border-gray-100 bg-white">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-sm">
              <thead className="bg-gray-50 text-xs text-gray-500">
                <tr>
                  <th className="px-4 py-3 text-left font-medium">仓库名称</th>
                  <th className="px-4 py-3 text-left font-medium">联系人</th>
                  <th className="px-4 py-3 text-left font-medium">联系电话</th>
                  <th className="px-4 py-3 text-left font-medium">地址</th>
                  <th className="px-4 py-3 text-left font-medium">状态</th>
                  <th className="px-4 py-3 text-left font-medium">默认</th>
                  <th className="px-4 py-3 text-left font-medium">更新时间</th>
                  <th className="px-4 py-3 text-right font-medium">操作</th>
                </tr>
              </thead>
              <tbody>
                {isLoading ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-16 text-center text-gray-400">
                      <Loader2 size={20} className="mx-auto animate-spin" />
                    </td>
                  </tr>
                ) : warehouses.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-16 text-center text-sm text-gray-400">
                      暂无仓库数据
                    </td>
                  </tr>
                ) : (
                  warehouses.map((row) => (
                    <tr key={row.id} className="border-t border-gray-100">
                      <td className="px-4 py-4">
                        <div className="font-medium text-gray-900">{row.name}</div>
                        {row.remark ? <div className="mt-1 text-xs text-gray-400">{row.remark}</div> : null}
                      </td>
                      <td className="px-4 py-4 text-gray-600">{row.contact_name || "—"}</td>
                      <td className="px-4 py-4 text-gray-600">{row.contact_phone || "—"}</td>
                      <td className="px-4 py-4 text-gray-600">{row.address || "—"}</td>
                      <td className="px-4 py-4">
                        <span
                          className={`rounded-full border px-2.5 py-1 text-xs font-medium ${
                            row.status === "启用"
                              ? "border-green-200 bg-green-50 text-green-700"
                              : "border-gray-200 bg-gray-100 text-gray-600"
                          }`}
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="px-4 py-4">
                        {row.is_default ? (
                          <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700">
                            默认仓库
                          </span>
                        ) : (
                          <span className="text-gray-400">—</span>
                        )}
                      </td>
                      <td className="px-4 py-4 text-gray-500">
                        {new Date(row.updated_at).toLocaleString("zh-CN")}
                      </td>
                      <td className="px-4 py-4">
                        <div className="flex justify-end gap-2">
                          <button
                            onClick={() => setDialog({ open: true, warehouse: row })}
                            className="rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 transition hover:bg-gray-50"
                          >
                            <span className="inline-flex items-center gap-1.5">
                              <Pencil size={14} />
                              编辑
                            </span>
                          </button>
                          <button
                            onClick={() => void handleDelete(row)}
                            disabled={row.is_default || deleteWarehouseMutation.isPending}
                            title={row.is_default ? "默认仓库不可删除" : undefined}
                            className="rounded-lg border border-red-200 px-3 py-1.5 text-xs text-red-600 transition hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40"
                          >
                            <span className="inline-flex items-center gap-1.5">
                              <Trash2 size={14} />
                              删除
                            </span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <WarehouseDialog
        open={dialog.open}
        warehouse={dialog.warehouse}
        busy={createWarehouseMutation.isPending || updateWarehouseMutation.isPending}
        onClose={() => setDialog({ open: false, warehouse: null })}
        onSubmit={handleSubmit}
      />
    </div>
  );
}

function WarehouseDialog({
  open,
  warehouse,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  warehouse: Warehouse | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (payload: WarehousePayload) => Promise<void>;
}) {
  const [name, setName] = useState(warehouse?.name ?? "");
  const [contactName, setContactName] = useState(warehouse?.contact_name ?? "");
  const [contactPhone, setContactPhone] = useState(warehouse?.contact_phone ?? "");
  const [address, setAddress] = useState(warehouse?.address ?? "");
  const [status, setStatus] = useState<WarehouseStatus>(warehouse?.status ?? "启用");
  const [isDefault, setIsDefault] = useState(warehouse?.is_default ?? false);
  const [remark, setRemark] = useState(warehouse?.remark ?? "");

  useEffect(() => {
    setName(warehouse?.name ?? "");
    setContactName(warehouse?.contact_name ?? "");
    setContactPhone(warehouse?.contact_phone ?? "");
    setAddress(warehouse?.address ?? "");
    setStatus(warehouse?.status ?? "启用");
    setIsDefault(warehouse?.is_default ?? false);
    setRemark(warehouse?.remark ?? "");
  }, [warehouse, open]);

  if (!open) return null;

  async function handleSubmit() {
    await onSubmit({
      name: name.trim(),
      contact_name: contactName.trim() || undefined,
      contact_phone: contactPhone.trim() || undefined,
      address: address.trim() || undefined,
      status,
      is_default: isDefault,
      remark: remark.trim() || undefined,
    });
  }

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/40 px-4 py-6">
      <div className="flex min-h-full items-center justify-center">
        <div className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
          <div className="flex items-start justify-between border-b border-gray-100 px-6 py-5">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl bg-blue-50 p-3 text-blue-600">
                <WarehouseIcon size={20} />
              </div>
              <div>
                <div className="text-xl font-semibold text-gray-900">
                  {warehouse ? "编辑仓库" : "新建仓库"}
                </div>
                <div className="mt-1 text-sm text-gray-500">
                  维护主仓库、分仓库和各地仓库的基础联系资料。
                </div>
              </div>
            </div>
            <button
              onClick={onClose}
              aria-label="关闭仓库弹窗"
              className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
            >
              <X size={18} />
            </button>
          </div>

          <div className="overflow-auto px-6 py-5">
            <div className="grid gap-4 md:grid-cols-2">
              <Field label="仓库名称">
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                  placeholder="例如：主仓库 / 北京仓 / 上海仓"
                />
              </Field>
              <Field label="状态">
                <PortalDropdown
                  value={status}
                  onChange={(value) => setStatus((value as WarehouseStatus) || "启用")}
                  options={WAREHOUSE_STATUSES.map((item) => ({ value: item, label: item }))}
                  className="h-11 w-full rounded-xl"
                />
              </Field>
              <Field label="联系人">
                <input
                  value={contactName}
                  onChange={(e) => setContactName(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <Field label="联系电话">
                <input
                  value={contactPhone}
                  onChange={(e) => setContactPhone(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <Field label="地址" className="md:col-span-2">
                <input
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <Field label="备注" className="md:col-span-2">
                <textarea
                  value={remark}
                  onChange={(e) => setRemark(e.target.value)}
                  rows={4}
                  className="w-full rounded-xl border border-gray-200 px-3 py-3 text-sm"
                />
              </Field>
            </div>

            <label className="mt-5 flex items-center gap-3 rounded-2xl border border-gray-200 bg-gray-50 px-4 py-3 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={isDefault}
                onChange={(e) => setIsDefault(e.target.checked)}
                className="h-4 w-4 rounded border-gray-300 text-blue-600"
              />
              设为默认仓库
            </label>
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-gray-100 px-6 py-4">
            <button
              onClick={onClose}
              className="rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-700 transition hover:bg-gray-50"
            >
              取消
            </button>
            <button
              onClick={() => void handleSubmit()}
              disabled={busy}
              className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? <Loader2 size={16} className="animate-spin" /> : null}
              保存仓库
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
}: {
  icon: ComponentType<{ size?: number; className?: string }>;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5">
      <div className="flex items-center gap-3">
        <div className="rounded-2xl bg-blue-50 p-3 text-blue-600">
          <Icon size={20} />
        </div>
        <div>
          <div className="text-xs text-gray-500">{label}</div>
          <div className="mt-1 text-2xl font-semibold text-gray-900">{value}</div>
        </div>
      </div>
    </div>
  );
}

function Field({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`flex flex-col gap-1.5 ${className ?? ""}`}>
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </div>
  );
}
