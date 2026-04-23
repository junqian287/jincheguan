"use client";

import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, GripVertical, Loader2, X } from "lucide-react";
import type { VehicleTypeOrderItem } from "@/features/catalog/inventory/types/vehicle";
import { cn } from "@/shared/lib/utils";

interface VehicleTypeOrderDialogProps {
  open: boolean;
  items: VehicleTypeOrderItem[];
  isSaving: boolean;
  onClose: () => void;
  onSave: (items: VehicleTypeOrderItem[]) => void;
}

export function VehicleTypeOrderDialog({
  open,
  items,
  isSaving,
  onClose,
  onSave,
}: VehicleTypeOrderDialogProps) {
  const [draftItems, setDraftItems] = useState(items);

  useEffect(() => {
    if (open) {
      setDraftItems(items);
    }
  }, [open, items]);

  if (!open) return null;

  function moveItem(index: number, direction: -1 | 1) {
    const nextIndex = index + direction;
    if (nextIndex < 0 || nextIndex >= draftItems.length) return;

    const next = [...draftItems];
    [next[index], next[nextIndex]] = [next[nextIndex], next[index]];
    setDraftItems(next.map((item, sortOrder) => ({ ...item, sort_order: sortOrder })));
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
          className="card-editorial relative flex max-h-[92vh] w-[480px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-start justify-between px-6 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div>
              <p className="label-caps mb-1">Order · 排序</p>
              <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                车型分类顺序
              </h3>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
                调整后三轮车分组、筛选项和编辑表单会同步更新。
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

          <div className="space-y-2 overflow-auto px-6 py-5">
            {draftItems.map((item, index) => (
              <div
                key={item.key}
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
                  <div className="text-[13.5px]" style={{ color: "var(--color-ink)" }}>
                    {item.label}
                  </div>
                  <div className="mt-0.5 text-[11px] tabular-nums" style={{ color: "var(--color-ink-faint)" }}>
                    当前第 {index + 1} 位
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => moveItem(index, -1)}
                    disabled={isSaving || index === 0}
                    className={cn(
                      "flex h-8 w-8 items-center justify-center transition-colors",
                      (index === 0 || isSaving) && "cursor-not-allowed"
                    )}
                    style={{
                      borderRadius: "var(--radius-sm)",
                      border: "1px solid var(--color-hairline)",
                      backgroundColor: "var(--color-surface)",
                      color: index === 0 || isSaving ? "var(--color-ink-faint)" : "var(--color-ink-muted)",
                    }}
                  >
                    <ArrowUp size={13} />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveItem(index, 1)}
                    disabled={isSaving || index === draftItems.length - 1}
                    className={cn(
                      "flex h-8 w-8 items-center justify-center transition-colors",
                      (index === draftItems.length - 1 || isSaving) && "cursor-not-allowed"
                    )}
                    style={{
                      borderRadius: "var(--radius-sm)",
                      border: "1px solid var(--color-hairline)",
                      backgroundColor: "var(--color-surface)",
                      color:
                        index === draftItems.length - 1 || isSaving
                          ? "var(--color-ink-faint)"
                          : "var(--color-ink-muted)",
                    }}
                  >
                    <ArrowDown size={13} />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div
            className="flex justify-end gap-3 px-6 py-4"
            style={{
              borderTop: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface-muted)",
            }}
          >
            <button
              type="button"
              onClick={onClose}
              disabled={isSaving}
              className="btn-outline disabled:opacity-50"
            >
              取消
            </button>
            <button
              type="button"
              onClick={() => onSave(draftItems.map((item, index) => ({ ...item, sort_order: index })))}
              disabled={isSaving}
              className={cn("btn-ink", isSaving && "opacity-60 cursor-not-allowed")}
            >
              {isSaving ? (
                <>
                  <Loader2 size={14} className="animate-spin" />
                  保存中...
                </>
              ) : (
                "保存顺序"
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
