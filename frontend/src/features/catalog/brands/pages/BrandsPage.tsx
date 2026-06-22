"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { BadgeCheck, Loader2, Pencil, Plus, Search, Tags, Trash2, X } from "lucide-react";
import {
  useCatalogBrands,
  useCreateCatalogBrand,
  useDeleteCatalogBrand,
  useUpdateCatalogBrand,
} from "@/features/catalog/brands/hooks/useBrands";
import type { Brand, BrandStatus } from "@/features/catalog/brands/types/brand";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";
import { PortalDropdown } from "@/shared/ui";
import { cn } from "@/shared/lib/utils";

const BRAND_STATUS_OPTIONS: BrandStatus[] = ["启用", "停用"];

type DialogState =
  | { open: false; brand: null }
  | { open: true; brand: Brand | null };

export function BrandsPage() {
  const [searchInput, setSearchInput] = usePersistentPageState("brands.searchInput", "");
  const [search, setSearch] = usePersistentPageState("brands.search", "");
  const [status, setStatus] = usePersistentPageState("brands.status", "全部");
  const [dialog, setDialog] = useState<DialogState>({ open: false, brand: null });

  const { data: brands = [], isLoading, isError } = useCatalogBrands({
    status: status as BrandStatus | "全部",
    search,
  });
  const createMutation = useCreateCatalogBrand();
  const updateMutation = useUpdateCatalogBrand();
  const deleteMutation = useDeleteCatalogBrand();

  const stats = useMemo(
    () => ({
      total: brands.length,
      enabled: brands.filter((item) => item.status === "启用").length,
      disabled: brands.filter((item) => item.status === "停用").length,
    }),
    [brands]
  );

  async function handleSubmit(payload: { name: string; status: BrandStatus }) {
    if (dialog.brand) {
      await updateMutation.mutateAsync({ id: dialog.brand.id, payload });
    } else {
      const created = await createMutation.mutateAsync({ name: payload.name });
      if (payload.status !== "启用") {
        await updateMutation.mutateAsync({ id: created.id, payload: { status: payload.status } });
      }
    }
    setDialog({ open: false, brand: null });
  }

  async function handleDelete(brand: Brand) {
    if (!window.confirm(`确认删除品牌"${brand.name}"吗？已被商品或颜色组使用的品牌不能删除。`)) return;
    await deleteMutation.mutateAsync(brand.id);
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <h1 className="text-4xl tracking-tight">品牌管理</h1>
        </div>
        <button onClick={() => setDialog({ open: true, brand: null })} className="btn-ink">
          <Plus size={14} />
          新建品牌
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="grid gap-4 md:grid-cols-3">
            <StatCard icon={<Tags size={16} />} label="品牌总数" value={String(stats.total)} />
            <StatCard icon={<BadgeCheck size={16} />} label="启用品牌" value={String(stats.enabled)} tone="success" />
            <StatCard icon={<Tags size={16} />} label="停用品牌" value={String(stats.disabled)} tone="muted" />
          </section>

          <section className="card-flat p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex flex-1 flex-col gap-1.5">
                <label className="label-caps">搜索品牌</label>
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
                    placeholder="品牌名称"
                    className="input-ink w-full pr-8 sm:max-w-md"
                  />
                </div>
              </div>
              <div className="flex w-full flex-col gap-1.5 sm:w-40">
                <label className="label-caps">状态</label>
                <PortalDropdown
                  value={status}
                  onChange={setStatus}
                  options={["全部", ...BRAND_STATUS_OPTIONS].map((item) => ({ value: item, label: item }))}
                />
              </div>
              <button onClick={() => setSearch(searchInput.trim())} className="btn-ink">
                查询
              </button>
            </div>
          </section>

          <section className="card-flat overflow-hidden">
            <div
              className="flex items-center justify-between px-5 py-4"
              style={{ borderBottom: "1px solid var(--color-hairline)" }}
            >
              <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                共 <span className="font-mono tabular-nums">{brands.length}</span> 个品牌
              </p>
            </div>

            {isLoading ? (
              <div className="flex justify-center py-20">
                <Loader2 size={20} className="animate-spin" style={{ color: "var(--color-ink-faint)" }} />
              </div>
            ) : isError ? (
              <div className="py-20 text-center text-[13px]" style={{ color: "var(--color-danger)" }}>
                品牌加载失败
              </div>
            ) : brands.length === 0 ? (
              <div className="py-20 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                暂无品牌
              </div>
            ) : (
              <div className="divide-y divide-[color:var(--color-hairline)]">
                {brands.map((brand) => (
                  <BrandRow
                    key={brand.id}
                    brand={brand}
                    busy={deleteMutation.isPending}
                    onEdit={() => setDialog({ open: true, brand })}
                    onDelete={() => void handleDelete(brand)}
                  />
                ))}
              </div>
            )}
          </section>
        </div>
      </div>

      <BrandDialog
        open={dialog.open}
        brand={dialog.brand}
        busy={createMutation.isPending || updateMutation.isPending}
        onClose={() => setDialog({ open: false, brand: null })}
        onSubmit={handleSubmit}
      />
    </div>
  );
}

function BrandRow({
  brand,
  busy,
  onEdit,
  onDelete,
}: {
  brand: Brand;
  busy: boolean;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <div className="flex flex-col gap-4 px-5 py-5 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex min-w-0 items-center gap-3">
        <span
          className="flex h-9 w-9 flex-shrink-0 items-center justify-center"
          style={{
            borderRadius: "var(--radius-md)",
            backgroundColor: "var(--color-accent-wash)",
            color: "var(--color-accent)",
          }}
        >
          <Tags size={16} />
        </span>
        <div className="min-w-0">
          <h2 className="truncate text-[15px] font-medium" style={{ color: "var(--color-ink)" }}>
            {brand.name}
          </h2>
          <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-faint)" }}>
            更新于 {new Date(brand.updated_at).toLocaleString("zh-CN")}
          </p>
        </div>
        <span className={brand.status === "启用" ? "pill pill-success" : "pill"}>
          {brand.status}
        </span>
      </div>

      <div className="flex flex-shrink-0 items-center gap-2">
        <button onClick={onEdit} className="btn-outline">
          <Pencil size={14} />
          编辑
        </button>
        <button
          onClick={onDelete}
          disabled={busy}
          className={cn("btn-outline", busy && "cursor-not-allowed opacity-60")}
          style={{ color: "var(--color-danger)" }}
        >
          <Trash2 size={14} />
          删除
        </button>
      </div>
    </div>
  );
}

function BrandDialog({
  open,
  brand,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  brand: Brand | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (payload: { name: string; status: BrandStatus }) => Promise<void>;
}) {
  const [name, setName] = useState(brand?.name ?? "");
  const [status, setStatus] = useState<BrandStatus>(brand?.status ?? "启用");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setName(brand?.name ?? "");
    setStatus(brand?.status ?? "启用");
    setError(null);
  }, [brand, open]);

  if (!open) return null;

  async function handleSubmit() {
    const normalizedName = name.trim();
    if (!normalizedName) {
      setError("请填写品牌名称");
      return;
    }
    await onSubmit({ name: normalizedName, status });
  }

  return (
    <div
      className="fixed inset-0 z-50 overflow-y-auto px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
    >
      <div className="flex min-h-full items-center justify-center">
        <div
          role="dialog"
          aria-modal="true"
          className="card-editorial flex max-h-[92vh] w-full max-w-xl flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-start justify-between px-6 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div className="flex items-center gap-3">
              <div
                className="flex h-10 w-10 items-center justify-center"
                style={{
                  borderRadius: "var(--radius-md)",
                  backgroundColor: "var(--color-accent-wash)",
                  color: "var(--color-accent)",
                }}
              >
                <Tags size={18} />
              </div>
              <div className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                {brand ? "编辑品牌" : "新建品牌"}
              </div>
            </div>
            <button onClick={onClose} aria-label="关闭品牌弹窗" className="btn-ghost p-2">
              <X size={16} />
            </button>
          </div>

          <div className="space-y-5 overflow-auto px-6 py-5">
            <Field label="品牌名称">
              <input
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  if (error) setError(null);
                }}
                className="input-ink w-full"
                placeholder="例如：金彭"
              />
            </Field>

            <Field label="状态">
              <PortalDropdown
                value={status}
                onChange={(value) => setStatus(value as BrandStatus)}
                options={BRAND_STATUS_OPTIONS.map((item) => ({ value: item, label: item }))}
              />
            </Field>

            {error ? (
              <p className="text-[12px]" style={{ color: "var(--color-danger)" }}>
                {error}
              </p>
            ) : null}
          </div>

          <div
            className="flex items-center justify-end gap-3 px-6 py-4"
            style={{
              borderTop: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface-muted)",
            }}
          >
            <button onClick={onClose} className="btn-outline">
              取消
            </button>
            <button onClick={() => void handleSubmit()} disabled={busy} className="btn-ink disabled:opacity-60">
              {busy ? <Loader2 size={14} className="animate-spin" /> : null}
              保存品牌
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function StatCard({
  icon,
  label,
  value,
  tone = "accent",
}: {
  icon: ReactNode;
  label: string;
  value: string;
  tone?: "accent" | "success" | "muted";
}) {
  const color = tone === "success" ? "var(--color-success)" : tone === "muted" ? "var(--color-ink-muted)" : "var(--color-accent)";
  return (
    <div className="card-flat p-5">
      <div className="flex items-center gap-3">
        <span
          className="flex h-9 w-9 items-center justify-center"
          style={{
            borderRadius: "var(--radius-md)",
            backgroundColor: "var(--color-surface-muted)",
            color,
          }}
        >
          {icon}
        </span>
        <div>
          <p className="label-caps">{label}</p>
          <p className="mt-1 font-mono text-[22px] tabular-nums" style={{ color: "var(--color-ink)" }}>
            {value}
          </p>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
    </label>
  );
}
