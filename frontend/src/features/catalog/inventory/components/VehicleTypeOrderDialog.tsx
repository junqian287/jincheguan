"use client";

import { useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  GripVertical,
  Loader2,
  Pencil,
  Plus,
  Save,
  Trash2,
  X,
} from "lucide-react";
import type { VehicleTypeDefinition } from "@/features/catalog/inventory/types/vehicle";
import {
  useCreateVehicleType,
  useDeleteVehicleType,
  useReorderVehicleTypes,
  useUpdateVehicleType,
} from "@/features/catalog/inventory/hooks/useVehicles";
import { cn } from "@/shared/lib/utils";

interface VehicleTypeManagementDialogProps {
  open: boolean;
  items: VehicleTypeDefinition[];
  onClose: () => void;
}

export function VehicleTypeManagementDialog({
  open,
  items,
  onClose,
}: VehicleTypeManagementDialogProps) {
  const [draftItems, setDraftItems] = useState(items);
  const [newName, setNewName] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");
  const createMutation = useCreateVehicleType();
  const updateMutation = useUpdateVehicleType();
  const deleteMutation = useDeleteVehicleType();
  const reorderMutation = useReorderVehicleTypes();
  const isSaving =
    createMutation.isPending ||
    updateMutation.isPending ||
    deleteMutation.isPending ||
    reorderMutation.isPending;

  useEffect(() => {
    if (!open) return;
    setDraftItems(items);
  }, [open, items]);

  if (!open) return null;

  function moveItem(index: number, direction: -1 | 1) {
    const nextIndex = index + direction;
    if (nextIndex < 0 || nextIndex >= draftItems.length) return;
    const next = [...draftItems];
    [next[index], next[nextIndex]] = [next[nextIndex], next[index]];
    setDraftItems(next.map((item, sortOrder) => ({ ...item, sort_order: sortOrder })));
  }

  function handleCreate() {
    const name = newName.trim();
    if (!name) return;
    createMutation.mutate(name, {
      onSuccess: (created) => {
        setDraftItems((current) => [...current, created]);
        setNewName("");
      },
    });
  }

  function startEditing(item: VehicleTypeDefinition) {
    setEditingId(item.id);
    setEditingName(item.name);
  }

  function saveEditing() {
    const name = editingName.trim();
    if (!editingId || !name) return;
    updateMutation.mutate(
      { id: editingId, name },
      {
        onSuccess: (updated) => {
          setDraftItems((current) =>
            current.map((item) => (item.id === updated.id ? updated : item))
          );
          setEditingId(null);
          setEditingName("");
        },
      }
    );
  }

  function handleDelete(item: VehicleTypeDefinition) {
    if (!window.confirm(`确认删除车型分类“${item.name}”？`)) return;
    deleteMutation.mutate(item.id, {
      onSuccess: () => {
        setDraftItems((current) =>
          current
            .filter((candidate) => candidate.id !== item.id)
            .map((candidate, index) => ({ ...candidate, sort_order: index }))
        );
      },
    });
  }

  function saveOrder() {
    reorderMutation.mutate(
      draftItems.map((item, index) => ({ id: item.id, sort_order: index })),
      { onSuccess: onClose }
    );
  }

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto px-4 py-6">
      <div
        className="absolute inset-0 backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={() => !isSaving && onClose()}
      />
      <div className="relative flex min-h-full items-center justify-center">
        <div
          className="card-editorial relative flex max-h-[92vh] w-[520px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-start justify-between px-6 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div>
              <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                车型分类管理
              </h3>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
                分类由公司统一维护，会同步到车型表单、筛选和分组。
              </p>
            </div>
            <button
              type="button"
              onClick={onClose}
              disabled={isSaving}
              className="btn-ghost p-2"
              style={{ color: "var(--color-ink-muted)" }}
              aria-label="关闭"
            >
              <X size={16} />
            </button>
          </div>

          <div className="flex gap-2 px-6 py-4" style={{ borderBottom: "1px solid var(--color-hairline)" }}>
            <input
              value={newName}
              onChange={(event) => setNewName(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  handleCreate();
                }
              }}
              maxLength={20}
              placeholder="输入新分类，例如：平板车"
              className="input-ink min-w-0 flex-1"
              disabled={isSaving}
            />
            <button
              type="button"
              onClick={handleCreate}
              disabled={isSaving || !newName.trim()}
              className="btn-ink disabled:cursor-not-allowed disabled:opacity-50"
            >
              {createMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
              新建分类
            </button>
          </div>

          <div className="space-y-2 overflow-auto px-6 py-5">
            {draftItems.length === 0 ? (
              <div
                className="rounded-xl border border-dashed px-4 py-10 text-center text-[13px]"
                style={{ color: "var(--color-ink-faint)", borderColor: "var(--color-hairline)" }}
              >
                暂无车型分类，请先创建一个分类。
              </div>
            ) : null}
            {draftItems.map((item, index) => (
              <div
                key={item.id}
                className="flex items-center gap-3 px-4 py-3 transition-colors"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                }}
              >
                <div style={{ color: "var(--color-ink-faint)" }}>
                  <GripVertical size={16} />
                </div>
                <div className="min-w-0 flex-1">
                  {editingId === item.id ? (
                    <input
                      value={editingName}
                      onChange={(event) => setEditingName(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") {
                          event.preventDefault();
                          saveEditing();
                        }
                        if (event.key === "Escape") setEditingId(null);
                      }}
                      maxLength={20}
                      className="input-ink h-8 w-full"
                      autoFocus
                    />
                  ) : (
                    <>
                      <div className="text-[13.5px]" style={{ color: "var(--color-ink)" }}>
                        {item.name}
                      </div>
                      <div className="mt-0.5 text-[11px] tabular-nums" style={{ color: "var(--color-ink-faint)" }}>
                        当前第 {index + 1} 位
                      </div>
                    </>
                  )}
                </div>
                <div className="flex items-center gap-1.5">
                  {editingId === item.id ? (
                    <button
                      type="button"
                      onClick={saveEditing}
                      disabled={isSaving || !editingName.trim()}
                      className="flex h-8 w-8 items-center justify-center rounded-md border"
                      aria-label="保存分类名称"
                    >
                      {updateMutation.isPending ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => startEditing(item)}
                      disabled={isSaving}
                      className="flex h-8 w-8 items-center justify-center rounded-md border"
                      aria-label="修改分类名称"
                    >
                      <Pencil size={13} />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => moveItem(index, -1)}
                    disabled={isSaving || index === 0}
                    className={cn("flex h-8 w-8 items-center justify-center rounded-md border", index === 0 && "opacity-40")}
                    aria-label="上移分类"
                  >
                    <ArrowUp size={13} />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveItem(index, 1)}
                    disabled={isSaving || index === draftItems.length - 1}
                    className={cn(
                      "flex h-8 w-8 items-center justify-center rounded-md border",
                      index === draftItems.length - 1 && "opacity-40"
                    )}
                    aria-label="下移分类"
                  >
                    <ArrowDown size={13} />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(item)}
                    disabled={isSaving}
                    className="flex h-8 w-8 items-center justify-center rounded-md border text-red-600"
                    aria-label="删除分类"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div
            className="flex justify-end gap-3 px-6 py-4"
            style={{ borderTop: "1px solid var(--color-hairline)", backgroundColor: "var(--color-surface-muted)" }}
          >
            <button type="button" onClick={onClose} disabled={isSaving} className="btn-outline disabled:opacity-50">
              取消
            </button>
            <button
              type="button"
              onClick={saveOrder}
              disabled={isSaving}
              className={cn("btn-ink", isSaving && "cursor-not-allowed opacity-60")}
            >
              {reorderMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
              保存顺序
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
