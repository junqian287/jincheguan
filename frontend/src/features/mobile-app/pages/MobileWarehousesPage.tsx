"use client";

import { AlertTriangle, Edit3, Loader2, Plus, Search, Warehouse as WarehouseIcon, X } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { toast } from "sonner";
import {
  useCreateWarehouse,
  useUpdateWarehouse,
  useWarehouses,
} from "@/features/inventory/warehouses/hooks/useWarehouses";
import type {
  Warehouse,
  WarehousePayload,
  WarehouseStatus,
} from "@/features/inventory/warehouses/types/warehouse";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn } from "@/shared/lib/utils";

const EMPTY_FORM: WarehousePayload = {
  name: "",
  contact_name: "",
  contact_phone: "",
  address: "",
  status: "启用",
  is_default: false,
  remark: "",
};

export function MobileWarehousesPage() {
  const { user } = useAuth();
  const canManageWarehouses = hasPermission(user, "warehouses.manage");
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [editingWarehouse, setEditingWarehouse] = useState<Warehouse | null>(null);
  const [form, setForm] = useState<WarehousePayload>(EMPTY_FORM);

  const warehousesQuery = useWarehouses(search, canManageWarehouses);
  const createMutation = useCreateWarehouse();
  const updateMutation = useUpdateWarehouse();
  const warehouses = useMemo(() => warehousesQuery.data?.items ?? [], [warehousesQuery.data?.items]);
  const isSaving = createMutation.isPending || updateMutation.isPending;
  function applySearch() {
    setSearch(searchDraft.trim());
  }

  function openCreate() {
    setEditingWarehouse(null);
    setForm(EMPTY_FORM);
    setFormOpen(true);
  }

  function openEdit(item: Warehouse) {
    setEditingWarehouse(item);
    setForm({
      name: item.name,
      contact_name: item.contact_name ?? "",
      contact_phone: item.contact_phone ?? "",
      address: item.address ?? "",
      status: item.status,
      is_default: item.is_default,
      remark: item.remark ?? "",
    });
    setFormOpen(true);
  }

  function closeForm() {
    setFormOpen(false);
    setEditingWarehouse(null);
    setForm(EMPTY_FORM);
  }

  function updateForm<K extends keyof WarehousePayload>(key: K, value: WarehousePayload[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submitForm() {
    const name = form.name.trim();
    if (!name) {
      toast.error("请填写仓库名称");
      return;
    }

    const payload: WarehousePayload = {
      name,
      contact_name: form.contact_name?.trim() || undefined,
      contact_phone: form.contact_phone?.trim() || undefined,
      address: form.address?.trim() || undefined,
      status: form.status,
      is_default: form.is_default,
      remark: form.remark?.trim() || undefined,
    };

    try {
      if (editingWarehouse) {
        await updateMutation.mutateAsync({ id: editingWarehouse.id, payload });
      } else {
        await createMutation.mutateAsync(payload);
      }
      closeForm();
    } catch {
      // Mutation hooks already display backend errors.
    }
  }

  if (!canManageWarehouses) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice title="暂无仓库权限" text="请联系管理员开通仓库管理权限后再维护仓库资料。" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">仓库管理</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">维护门店仓库、联系人和默认仓</div>
        </div>
        <button
          type="button"
          onClick={openCreate}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#111827] px-3 text-[12px] font-medium text-white"
        >
          <Plus size={14} />
          新增
        </button>
      </header>

      {formOpen ? (
        <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
          <div className="flex items-center justify-between">
            <div className="text-[14px] font-semibold text-[#111827]">
              {editingWarehouse ? "编辑仓库" : "新增仓库"}
            </div>
            <button type="button" onClick={closeForm} className="rounded-full p-1 text-[#64748b]">
              <X size={18} />
            </button>
          </div>

          <MobileField label="仓库名称">
            <input
              value={form.name}
              onChange={(event) => updateForm("name", event.target.value)}
              className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
              placeholder="例如：总仓、门店仓"
            />
          </MobileField>

          <div className="grid grid-cols-2 gap-2">
            <MobileField label="联系人">
              <input
                value={form.contact_name ?? ""}
                onChange={(event) => updateForm("contact_name", event.target.value)}
                className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
                placeholder="可不填"
              />
            </MobileField>
            <MobileField label="联系电话">
              <input
                value={form.contact_phone ?? ""}
                onChange={(event) => updateForm("contact_phone", event.target.value)}
                className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
                placeholder="可不填"
              />
            </MobileField>
          </div>

          <MobileField label="地址">
            <input
              value={form.address ?? ""}
              onChange={(event) => updateForm("address", event.target.value)}
              className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
              placeholder="仓库地址"
            />
          </MobileField>

          <div className="grid grid-cols-2 gap-2">
            <MobileField label="状态">
              <select
                value={form.status}
                onChange={(event) => updateForm("status", event.target.value as WarehouseStatus)}
                className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
              >
                <option value="启用">启用</option>
                <option value="停用">停用</option>
              </select>
            </MobileField>
            <label className="flex h-full min-h-[62px] items-end">
              <span className="flex h-10 w-full items-center gap-2 rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] text-[#111827]">
                <input
                  type="checkbox"
                  checked={form.is_default}
                  onChange={(event) => updateForm("is_default", event.target.checked)}
                />
                设为默认仓
              </span>
            </label>
          </div>

          <MobileField label="备注">
            <textarea
              value={form.remark ?? ""}
              onChange={(event) => updateForm("remark", event.target.value)}
              className="min-h-[72px] w-full resize-none rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 py-2 text-[13px] outline-none focus:border-[#111827]"
              placeholder="可填写配送范围、存放说明等"
            />
          </MobileField>

          <button
            type="button"
            onClick={submitForm}
            disabled={isSaving}
            className="h-11 w-full rounded-xl bg-[#111827] text-[13px] font-semibold text-white disabled:opacity-60"
          >
            {isSaving ? "保存中" : "保存仓库"}
          </button>
        </section>
      ) : null}

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
          <input
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") applySearch();
            }}
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
            placeholder="搜索名称、联系人、电话、地址"
          />
        </div>
        <button type="button" onClick={applySearch} className="h-10 w-full rounded-xl bg-[#111827] text-[13px] font-medium text-white">
          搜索仓库
        </button>
      </section>

      <section className="space-y-3 pb-2">
        {warehousesQuery.isLoading ? (
          <div className="flex items-center justify-center rounded-xl border border-[#e5e7eb] bg-white py-8 text-[13px] text-[#64748b]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            同步仓库中
          </div>
        ) : warehousesQuery.isError ? (
          <Notice title="仓库加载失败" text="请稍后重试，或检查当前账号的仓库权限。" />
        ) : warehouses.length === 0 ? (
          <Notice title="暂无仓库" text="可以先新增一个总仓或门店仓。" />
        ) : (
          warehouses.map((warehouse) => (
            <WarehouseCard key={warehouse.id} warehouse={warehouse} onEdit={() => openEdit(warehouse)} />
          ))
        )}
      </section>
    </div>
  );
}

function MobileField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-[12px] font-medium text-[#475569]">{label}</span>
      {children}
    </label>
  );
}

function WarehouseCard({ warehouse, onEdit }: { warehouse: Warehouse; onEdit: () => void }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <WarehouseIcon size={16} className="text-[#475569]" />
            <span className="truncate text-[15px] font-semibold text-[#111827]">{warehouse.name}</span>
            {warehouse.is_default ? (
              <span className="rounded-full bg-[#eef2ff] px-2 py-0.5 text-[11px] font-medium text-[#3730a3]">
                默认
              </span>
            ) : null}
          </div>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {warehouse.contact_name || "未填联系人"} · {warehouse.contact_phone || "未填电话"}
          </div>
        </div>
        <button
          type="button"
          onClick={onEdit}
          className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#e5e7eb] px-2 text-[12px] font-medium text-[#334155]"
        >
          <Edit3 size={13} />
          编辑
        </button>
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-[12px]">
        <span className={cn("rounded-full px-2 py-1", warehouse.status === "启用" ? "bg-[#ecfdf3] text-[#067647]" : "bg-[#f1f5f9] text-[#64748b]")}>
          {warehouse.status}
        </span>
        {warehouse.address ? <span className="rounded-full bg-[#f8fafc] px-2 py-1 text-[#475569]">{warehouse.address}</span> : null}
      </div>
      {warehouse.remark ? <div className="mt-3 rounded-lg bg-[#f8fafc] px-3 py-2 text-[12px] text-[#475569]">{warehouse.remark}</div> : null}
    </article>
  );
}

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-[#cbd5e1] bg-white px-5 py-8 text-center">
      <AlertTriangle className="mx-auto h-5 w-5 text-[#94a3b8]" />
      <div className="mt-2 text-[13px] font-semibold text-[#111827]">{title}</div>
      <div className="mt-1 text-[12px] leading-5 text-[#64748b]">{text}</div>
    </div>
  );
}
