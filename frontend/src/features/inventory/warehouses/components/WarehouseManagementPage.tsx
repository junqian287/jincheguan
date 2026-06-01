"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ArrowLeft,
  Loader2,
  MapPinHouse,
  Pencil,
  Plus,
  Search,
  Trash2,
  Warehouse as WarehouseIcon,
} from "lucide-react";
import { useAuth } from "@/shared/auth";
import { PortalDropdown } from "@/shared/ui";
import {
  useCreateWarehouse,
  useDeleteWarehouse,
  useUpdateWarehouse,
  useWarehouses,
} from "@/features/inventory/warehouses/hooks/useWarehouses";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { hasPermission } from "@/shared/auth/permissions";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";
import type { Warehouse, WarehousePayload, WarehouseStatus } from "@/features/inventory/warehouses/types/warehouse";

const WAREHOUSE_STATUSES: WarehouseStatus[] = ["启用", "停用"];

type WarehouseDialogState =
  | { open: false; warehouse: null }
  | { open: true; warehouse: Warehouse | null };

export default function WarehouseManagementPage({
  embedded = false,
}: {
  embedded?: boolean;
} = {}) {
  const { user } = useAuth();
  const canManageWarehouses = hasPermission(user, "warehouses.manage");
  const [searchInput, setSearchInput] = usePersistentPageState("warehouses.searchInput", "");
  const [search, setSearch] = usePersistentPageState("warehouses.search", "");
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
  const assistantContextWarehouse = dialog.open ? dialog.warehouse : null;

  useEffect(() => {
    if (!assistantContextWarehouse) return undefined;

    return setAssistantPageContextOverride({
      resource_type: "warehouse",
      resource_id: assistantContextWarehouse.id,
      filters: {
        warehouse_id: assistantContextWarehouse.id,
        warehouse_name: assistantContextWarehouse.name,
        name: assistantContextWarehouse.name,
        contact_name: assistantContextWarehouse.contact_name || undefined,
        contact_phone: assistantContextWarehouse.contact_phone || undefined,
        address: assistantContextWarehouse.address || undefined,
        status: assistantContextWarehouse.status,
        is_default: assistantContextWarehouse.is_default,
      },
    });
  }, [assistantContextWarehouse]);

  async function handleSubmit(payload: WarehousePayload) {
    if (dialog.warehouse) {
      await updateWarehouseMutation.mutateAsync({ id: dialog.warehouse.id, payload });
    } else {
      await createWarehouseMutation.mutateAsync(payload);
    }
    setDialog({ open: false, warehouse: null });
  }

  async function handleDelete(warehouse: Warehouse) {
    if (!window.confirm(`确认删除仓库"${warehouse.name}"吗？`)) return;
    await deleteWarehouseMutation.mutateAsync(warehouse.id);
  }

  if (!canManageWarehouses) {
    return (
      <div className="flex h-full items-center justify-center px-8" style={{ backgroundColor: "var(--color-canvas)" }}>
        <div className="card-editorial px-10 py-12 text-center max-w-md" style={{ borderRadius: "var(--radius-2xl)" }}>
          <div
            className="mx-auto mb-4 flex h-10 w-10 items-center justify-center"
            style={{
              borderRadius: "var(--radius-md)",
              backgroundColor: "var(--color-warning-wash)",
              color: "var(--color-warning)",
            }}
          >
            <WarehouseIcon size={18} />
          </div>
          <h2 className="font-display text-[22px] tracking-tight" style={{ color: "var(--color-ink)" }}>
            无权限访问存货仓库
          </h2>
          <p className="mt-2 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            当前角色没有维护仓库基础资料的权限。
          </p>
        </div>
      </div>
    );
  }

  if (dialog.open) {
    return (
      <WarehouseFormPage
        warehouse={dialog.warehouse}
        busy={createWarehouseMutation.isPending || updateWarehouseMutation.isPending}
        onBack={() => setDialog({ open: false, warehouse: null })}
        onSubmit={handleSubmit}
      />
    );
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className={
          embedded
            ? "flex flex-col gap-4 px-6 pb-6 pt-8 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
            : "flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        }
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <h1 className={embedded ? "text-[28px] font-medium tracking-tight" : "text-4xl tracking-tight"}>
            存货仓库
          </h1>
        </div>
        <button onClick={() => setDialog({ open: true, warehouse: null })} className="btn-ink">
          <Plus size={14} />
          新建仓库
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="grid gap-4 md:grid-cols-3">
            <StatCard icon={<WarehouseIcon size={16} />} label="仓库总数" value={String(stats.total)} tone="ink" />
            <StatCard icon={<MapPinHouse size={16} />} label="启用仓库" value={String(stats.enabled)} tone="success" />
            <StatCard icon={<WarehouseIcon size={16} />} label="默认仓库" value={stats.defaultWarehouse} tone="accent" />
          </section>

          <section className="card-flat p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex flex-col gap-1.5 flex-1">
                <label className="label-caps">搜索仓库</label>
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-faint)" }}
                  />
                  <input
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && setSearch(searchInput.trim())}
                    placeholder="名称 / 联系人 / 电话 / 地址"
                    className="input-ink w-full pr-8 sm:max-w-md"
                  />
                </div>
              </div>
              <button onClick={() => setSearch(searchInput.trim())} className="btn-ink">
                查询
              </button>
            </div>
          </section>

          <section className="card-flat overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4" style={{ borderBottom: "1px solid var(--color-hairline)" }}>
              <div>
                <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  共 <span className="font-mono tabular-nums">{warehouses.length}</span> 条记录
                </p>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px] text-[13px]">
                <thead>
                  <tr>
                    <TH>仓库名称</TH>
                    <TH>联系人</TH>
                    <TH>联系电话</TH>
                    <TH>地址</TH>
                    <TH>状态</TH>
                    <TH>默认</TH>
                    <TH>更新时间</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={8} className="px-4 py-16 text-center">
                        <Loader2 size={18} className="mx-auto animate-spin" style={{ color: "var(--color-ink-faint)" }} />
                      </td>
                    </tr>
                  ) : warehouses.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="px-4 py-16 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                        暂无仓库数据
                      </td>
                    </tr>
                  ) : (
                    warehouses.map((row) => (
                      <tr key={row.id} style={{ borderTop: "1px solid var(--color-hairline)" }}>
                        <TD>
                          <div style={{ color: "var(--color-ink)", fontWeight: 500 }}>{row.name}</div>
                          {row.remark ? (
                            <div className="mt-1 text-[12px]" style={{ color: "var(--color-ink-faint)" }}>
                              {row.remark}
                            </div>
                          ) : null}
                        </TD>
                        <TD muted>{row.contact_name || "—"}</TD>
                        <TD muted mono>
                          {row.contact_phone || "—"}
                        </TD>
                        <TD muted>{row.address || "—"}</TD>
                        <TD>
                          <span className={row.status === "启用" ? "pill pill-success" : "pill"}>{row.status}</span>
                        </TD>
                        <TD>{row.is_default ? <span className="pill pill-accent">默认仓库</span> : <span style={{ color: "var(--color-ink-faint)" }}>—</span>}</TD>
                        <TD muted mono>
                          {new Date(row.updated_at).toLocaleString("zh-CN")}
                        </TD>
                        <TD align="right">
                          <div className="flex justify-end gap-2">
                            <button onClick={() => setDialog({ open: true, warehouse: row })} className="btn-ghost text-[12px]">
                              <Pencil size={12} />
                              编辑
                            </button>
                            <button
                              onClick={() => void handleDelete(row)}
                              disabled={row.is_default || deleteWarehouseMutation.isPending}
                              title={row.is_default ? "默认仓库不可删除" : undefined}
                              className="btn-ghost text-[12px] disabled:cursor-not-allowed disabled:opacity-40"
                              style={{ color: "var(--color-danger)" }}
                            >
                              <Trash2 size={12} />
                              删除
                            </button>
                          </div>
                        </TD>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>

    </div>
  );
}

function WarehouseFormPage({
  warehouse,
  busy,
  onBack,
  onSubmit,
}: {
  warehouse: Warehouse | null;
  busy: boolean;
  onBack: () => void;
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
  }, [warehouse]);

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
    <div className="flex h-full flex-col bg-[var(--color-canvas)] animate-fade-in">
      <header className="border-b border-[var(--color-hairline)] px-6 py-5 sm:px-10 lg:px-14">
        <button type="button" onClick={onBack} className="btn-ghost mb-4 h-8 px-2 text-[12px]">
          <ArrowLeft size={13} />
          返回存货仓库
        </button>
        <div className="flex items-center gap-3">
          <div
            className="flex h-10 w-10 items-center justify-center"
            style={{
              borderRadius: "var(--radius-md)",
              backgroundColor: "var(--color-accent-wash)",
              color: "var(--color-accent)",
            }}
          >
            <WarehouseIcon size={18} />
          </div>
          <div>
            <h1 className="text-[28px] font-medium tracking-tight">
              {warehouse ? "编辑仓库" : "新建仓库"}
            </h1>
            <p className="mt-1 text-[12px] text-[var(--color-ink-muted)]">
              维护仓库基础信息、状态和默认仓库。
            </p>
          </div>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-6 sm:px-10 lg:px-14">
        <section className="card-flat max-w-3xl overflow-hidden">
          <div className="px-6 py-5">
            <div className="grid gap-4 md:grid-cols-2">
              <Field label="仓库名称">
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="input-ink w-full"
                  placeholder="主仓库 / 北京仓 / 上海仓"
                />
              </Field>
              <Field label="状态">
                <PortalDropdown
                  value={status}
                  onChange={(value) => setStatus((value as WarehouseStatus) || "启用")}
                  options={WAREHOUSE_STATUSES.map((item) => ({ value: item, label: item }))}
                  className="input-ink w-full"
                />
              </Field>
              <Field label="联系人">
                <input value={contactName} onChange={(e) => setContactName(e.target.value)} className="input-ink w-full" />
              </Field>
              <Field label="联系电话">
                <input value={contactPhone} onChange={(e) => setContactPhone(e.target.value)} className="input-ink font-mono w-full" />
              </Field>
              <Field label="地址" className="md:col-span-2">
                <input value={address} onChange={(e) => setAddress(e.target.value)} className="input-ink w-full" />
              </Field>
              <Field label="备注" className="md:col-span-2">
                <textarea value={remark} onChange={(e) => setRemark(e.target.value)} rows={4} className="input-ink w-full py-3 resize-none" />
              </Field>
            </div>

            <label
              className="mt-5 flex items-center gap-3 px-4 py-3 text-[13px]"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-surface-muted)",
                color: "var(--color-ink)",
              }}
            >
              <input
                type="checkbox"
                checked={isDefault}
                onChange={(e) => setIsDefault(e.target.checked)}
                className="h-4 w-4 rounded"
                style={{ accentColor: "var(--color-accent)" }}
              />
              设为默认仓库
            </label>
          </div>

          <div
            className="flex items-center justify-end gap-3 px-6 py-4"
            style={{ borderTop: "1px solid var(--color-hairline)", backgroundColor: "var(--color-surface-muted)" }}
          >
            <button onClick={onBack} className="btn-outline">
              取消
            </button>
            <button onClick={() => void handleSubmit()} disabled={busy} className="btn-ink disabled:opacity-60">
              {busy ? <Loader2 size={14} className="animate-spin" /> : null}
              保存仓库
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}

function StatCard({
  icon,
  label,
  value,
  tone = "ink",
}: {
  icon: ReactNode;
  label: string;
  value: string;
  tone?: "ink" | "success" | "warning" | "accent" | "danger";
}) {
  const toneStyle: Record<string, { bg: string; color: string }> = {
    ink: { bg: "var(--color-ink-wash)", color: "var(--color-ink)" },
    success: { bg: "var(--color-success-wash)", color: "var(--color-success)" },
    warning: { bg: "var(--color-warning-wash)", color: "var(--color-warning)" },
    accent: { bg: "var(--color-accent-wash)", color: "var(--color-accent)" },
    danger: { bg: "var(--color-danger-wash)", color: "var(--color-danger)" },
  };
  const t = toneStyle[tone];
  return (
    <div className="card-flat p-5">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
            {label}
          </div>
          <div
            className="mt-3 font-display tracking-tight tabular-nums"
            style={{ color: "var(--color-ink)", fontSize: "26px", lineHeight: 1.1 }}
          >
            {value}
          </div>
        </div>
        <div
          className="flex h-9 w-9 items-center justify-center"
          style={{ borderRadius: "var(--radius-md)", backgroundColor: t.bg, color: t.color }}
        >
          {icon}
        </div>
      </div>
    </div>
  );
}

function TH({ children, align = "left" }: { children: ReactNode; align?: "left" | "right" | "center" }) {
  return (
    <th
      className="label-caps px-4 py-3"
      style={{
        textAlign: align,
        color: "var(--color-ink-muted)",
        fontWeight: 500,
        backgroundColor: "var(--color-surface-muted)",
      }}
    >
      {children}
    </th>
  );
}

function TD({
  children,
  align = "left",
  mono,
  muted,
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
  mono?: boolean;
  muted?: boolean;
}) {
  return (
    <td
      className={`px-4 py-4 ${mono ? "font-mono tabular-nums" : ""}`}
      style={{
        textAlign: align,
        color: muted ? "var(--color-ink-muted)" : "var(--color-ink)",
      }}
    >
      {children}
    </td>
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
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}
