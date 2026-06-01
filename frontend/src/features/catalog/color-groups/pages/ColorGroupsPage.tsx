"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  Loader2,
  Palette,
  Pencil,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import {
  useColorGroups,
  useCreateColorGroup,
  useDeleteColorGroup,
  useUpdateColorGroup,
} from "@/features/catalog/color-groups/hooks/useColorGroups";
import type {
  ColorGroup,
  ColorGroupPayload,
} from "@/features/catalog/color-groups/types/color-group";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { useBrands } from "@/features/catalog/inventory/hooks/useVehicles";
import { isValidColorName, normalizeColor } from "@/features/catalog/color-groups/lib/colorValidation";
import { cn } from "@/shared/lib/utils";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";
import { PortalDropdown } from "@/shared/ui";

type DialogState =
  | { open: false; group: null }
  | { open: true; group: ColorGroup | null };

export function ColorGroupsPage() {
  const [searchInput, setSearchInput] = usePersistentPageState("color-groups.searchInput", "");
  const [search, setSearch] = usePersistentPageState("color-groups.search", "");
  const [dialog, setDialog] = useState<DialogState>({ open: false, group: null });

  const { data: groups = [], isLoading, isError } = useColorGroups();
  const {
    data: brandOptions = [],
    isLoading: isBrandsLoading,
    isError: isBrandsError,
  } = useBrands("全部");
  const createMutation = useCreateColorGroup();
  const updateMutation = useUpdateColorGroup();
  const deleteMutation = useDeleteColorGroup();

  const filteredGroups = useMemo(() => {
    const keyword = search.trim().toLocaleLowerCase();
    if (!keyword) return groups;
    return groups.filter((group) => {
      const text = `${group.brand} ${group.name} ${(group.colors ?? []).join(" ")}`.toLocaleLowerCase();
      return text.includes(keyword);
    });
  }, [groups, search]);
  const assistantContextGroup = dialog.open ? dialog.group : null;

  useEffect(() => {
    if (!assistantContextGroup) return undefined;

    return setAssistantPageContextOverride({
      resource_type: "color_group",
      resource_id: assistantContextGroup.id,
      filters: {
        color_group_id: assistantContextGroup.id,
        color_group_name: assistantContextGroup.name,
        color_group: assistantContextGroup.name,
        name: assistantContextGroup.name,
        brand: assistantContextGroup.brand,
        colors: assistantContextGroup.colors,
      },
    });
  }, [assistantContextGroup]);

  async function handleSubmit(payload: ColorGroupPayload) {
    if (dialog.group) {
      await updateMutation.mutateAsync({ id: dialog.group.id, payload });
    } else {
      await createMutation.mutateAsync(payload);
    }
    setDialog({ open: false, group: null });
  }

  async function handleDelete(group: ColorGroup) {
    if (!window.confirm(`确认删除颜色组"${group.brand} / ${group.name}"吗？`)) return;
    await deleteMutation.mutateAsync(group.id);
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <h1 className="text-4xl tracking-tight">颜色管理</h1>
        </div>
        <button onClick={() => setDialog({ open: true, group: null })} className="btn-ink">
          <Plus size={14} />
          新建颜色组
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="card-flat p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex flex-1 flex-col gap-1.5">
                <label className="label-caps">搜索颜色组</label>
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
                    placeholder="品牌 / 组名 / 颜色"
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
            <div
              className="flex items-center justify-between px-5 py-4"
              style={{ borderBottom: "1px solid var(--color-hairline)" }}
            >
              <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                共 <span className="font-mono tabular-nums">{filteredGroups.length}</span> 个颜色组
              </p>
            </div>

            {isLoading ? (
              <div className="flex justify-center py-20">
                <Loader2 size={20} className="animate-spin" style={{ color: "var(--color-ink-faint)" }} />
              </div>
            ) : isError ? (
              <div className="flex flex-col items-center justify-center gap-3 py-20">
                <AlertTriangle size={20} style={{ color: "var(--color-danger)" }} />
                <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  颜色组加载失败
                </p>
              </div>
            ) : filteredGroups.length === 0 ? (
              <div className="py-20 text-center text-[13px]" style={{ color: "var(--color-ink-faint)" }}>
                暂无颜色组
              </div>
            ) : (
              <div className="divide-y divide-[color:var(--color-hairline)]">
                {filteredGroups.map((group) => (
                  <ColorGroupRow
                    key={group.id}
                    group={group}
                    deleting={deleteMutation.isPending}
                    onEdit={() => setDialog({ open: true, group })}
                    onDelete={() => void handleDelete(group)}
                  />
                ))}
              </div>
            )}
          </section>
        </div>
      </div>

      <ColorGroupDialog
        open={dialog.open}
        group={dialog.group}
        busy={createMutation.isPending || updateMutation.isPending}
        brandOptions={brandOptions}
        brandsLoading={isBrandsLoading}
        brandsError={isBrandsError}
        onClose={() => setDialog({ open: false, group: null })}
        onSubmit={handleSubmit}
      />
    </div>
  );
}

function ColorGroupRow({
  group,
  deleting,
  onEdit,
  onDelete,
}: {
  group: ColorGroup;
  deleting: boolean;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <div className="flex flex-col gap-4 px-5 py-5 lg:flex-row lg:items-center lg:justify-between">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-3">
          <span
            className="flex h-9 w-9 flex-shrink-0 items-center justify-center"
            style={{
              borderRadius: "var(--radius-md)",
              backgroundColor: "var(--color-accent-wash)",
              color: "var(--color-accent)",
            }}
          >
            <Palette size={17} />
          </span>
          <div className="min-w-0">
            <h2 className="truncate text-[15px] font-medium" style={{ color: "var(--color-ink)" }}>
              {group.name}
            </h2>
            <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-faint)" }}>
              {group.brand} · {(group.colors ?? []).length} 个颜色
            </p>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          {(group.colors ?? []).map((color) => (
            <ColorChip key={color}>{color}</ColorChip>
          ))}
        </div>
      </div>
      <div className="flex flex-shrink-0 items-center gap-2">
        <button onClick={onEdit} className="btn-outline">
          <Pencil size={14} />
          编辑
        </button>
        <button
          onClick={onDelete}
          disabled={deleting}
          className={cn("btn-outline", deleting && "cursor-not-allowed opacity-60")}
          style={{ color: "var(--color-danger)" }}
        >
          <Trash2 size={14} />
          删除
        </button>
      </div>
    </div>
  );
}

function ColorGroupDialog({
  open,
  group,
  busy,
  brandOptions,
  brandsLoading,
  brandsError,
  onClose,
  onSubmit,
}: {
  open: boolean;
  group: ColorGroup | null;
  busy: boolean;
  brandOptions: string[];
  brandsLoading: boolean;
  brandsError: boolean;
  onClose: () => void;
  onSubmit: (payload: ColorGroupPayload) => Promise<void>;
}) {
  const [name, setName] = useState(group?.name ?? "");
  const [brand, setBrand] = useState(group?.brand ?? "");
  const [colors, setColors] = useState<string[]>(group?.colors ?? []);
  const [colorInput, setColorInput] = useState("");
  const [error, setError] = useState<string | null>(null);

  const selectableBrands = useMemo(() => {
    const names: string[] = [];
    const seen = new Set<string>();
    const addBrand = (rawValue: string | null | undefined) => {
      const value = rawValue?.trim();
      if (!value) return;
      const key = value.toLocaleLowerCase();
      if (seen.has(key)) return;
      seen.add(key);
      names.push(value);
    };

    brandOptions.forEach(addBrand);
    addBrand(group?.brand);
    return names;
  }, [brandOptions, group?.brand]);

  useEffect(() => {
    setName(group?.name ?? "");
    setBrand(group?.brand ?? "");
    setColors(group?.colors ?? []);
    setColorInput("");
    setError(null);
  }, [group, open]);

  if (!open) return null;

  function addColor(rawValue: string) {
    const color = normalizeColor(rawValue);
    if (!color) {
      setError("请输入颜色名称");
      return;
    }
    if (!isValidColorName(color)) {
      setError("请输入中文颜色名称，例如白色、冰沙绿、冰川蓝");
      return;
    }
    if (colors.some((item) => item.toLocaleLowerCase() === color.toLocaleLowerCase())) {
      setError(`颜色“${color}”重复，请检查`);
      return;
    }
    setColors((current) => [...current, color]);
    setColorInput("");
    setError(null);
  }

  function removeColor(color: string) {
    setColors((current) => current.filter((item) => item !== color));
    setError(null);
  }

  async function handleSubmit() {
    const normalizedBrand = brand.trim();
    const normalizedName = name.trim();
    if (!normalizedBrand) {
      setError("请填写品牌");
      return;
    }
    if (brandsError) {
      setError("品牌列表加载失败，请稍后重试");
      return;
    }
    if (!selectableBrands.some((item) => item === normalizedBrand)) {
      setError("请选择已创建的品牌");
      return;
    }
    if (!normalizedName) {
      setError("请填写颜色组名称");
      return;
    }
    await onSubmit({
      brand: normalizedBrand,
      name: normalizedName,
      colors,
    });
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
          className="card-editorial flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden animate-fade-in-up"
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
                <Palette size={18} />
              </div>
              <div>
                <div className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                  {group ? "编辑颜色组" : "新建颜色组"}
                </div>
              </div>
            </div>
            <button
              onClick={onClose}
              aria-label="关闭颜色组弹窗"
              className="btn-ghost p-2"
              style={{ color: "var(--color-ink-muted)" }}
            >
              <X size={16} />
            </button>
          </div>

          <div className="space-y-5 overflow-auto px-6 py-5">
            <Field label="品牌">
              <PortalDropdown
                value={brand}
                onChange={(value) => {
                  setBrand(value);
                  if (error) setError(null);
                }}
                disabled={brandsLoading || brandsError || selectableBrands.length === 0}
                placeholder={
                  brandsLoading
                    ? "品牌加载中"
                    : selectableBrands.length > 0
                      ? "请选择品牌"
                      : "暂无可选品牌"
                }
                options={selectableBrands.map((option) => ({
                  value: option,
                  label: option,
                }))}
                className={cn(
                  "input-ink w-full",
                  (brandsLoading || brandsError || selectableBrands.length === 0) &&
                    "cursor-not-allowed opacity-60"
                )}
              />
            </Field>

            <Field label="颜色组名称">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="input-ink w-full"
                placeholder="休闲车颜色组 / 三开颜色组"
              />
            </Field>

            <Field label="组内颜色">
              <div className="flex gap-2">
                <input
                  value={colorInput}
                  onChange={(e) => {
                    setColorInput(e.target.value);
                    if (error) setError(null);
                  }}
                  onKeyDown={(e) => {
                    if (e.key !== "Enter") return;
                    e.preventDefault();
                    addColor(colorInput);
                  }}
                  className="input-ink w-full"
                  placeholder="例如：冰川蓝"
                />
                <button
                  type="button"
                  onClick={() => addColor(colorInput)}
                  disabled={!colorInput.trim()}
                  className={cn("btn-ink flex-shrink-0", !colorInput.trim() && "cursor-not-allowed opacity-40")}
                >
                  添加
                </button>
              </div>
            </Field>

            {error ? (
              <p className="text-[12px]" style={{ color: "var(--color-danger)" }}>
                {error}
              </p>
            ) : null}

            <div
              className="min-h-24 px-4 py-4"
              style={{
                borderRadius: "var(--radius-md)",
                border: "1px dashed var(--color-hairline)",
                backgroundColor: "var(--color-surface-muted)",
              }}
            >
              {colors.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {colors.map((color) => (
                    <span
                      key={color}
                      className="inline-flex items-center gap-2 px-3 py-1.5 text-[12.5px]"
                      style={{
                        borderRadius: "var(--radius-full)",
                        border: "1px solid var(--color-hairline)",
                        backgroundColor: "var(--color-surface)",
                        color: "var(--color-ink)",
                      }}
                    >
                      {color}
                      <button
                        type="button"
                        onClick={() => removeColor(color)}
                        aria-label={`删除颜色 ${color}`}
                        className="transition-colors"
                        style={{ color: "var(--color-ink-faint)" }}
                      >
                        <X size={13} />
                      </button>
                    </span>
                  ))}
                </div>
              ) : (
                <p className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                  暂未添加颜色。
                </p>
              )}
            </div>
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
            <button
              onClick={() => void handleSubmit()}
              disabled={busy}
              className="btn-ink disabled:opacity-60"
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : null}
              保存颜色组
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function ColorChip({ children }: { children: ReactNode }) {
  return (
    <span
      className="inline-flex items-center px-3 py-1.5 text-[12.5px]"
      style={{
        borderRadius: "var(--radius-full)",
        border: "1px solid var(--color-hairline)",
        backgroundColor: "var(--color-surface-muted)",
        color: "var(--color-ink)",
      }}
    >
      {children}
    </span>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}
