"use client";

import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, GripVertical, Loader2, X } from "lucide-react";
import type { NavigationItem } from "@/shared/layout/types/navigation";

interface NavigationOrderDialogProps {
  open: boolean;
  items: NavigationItem[];
  isSaving: boolean;
  onClose: () => void;
  onSave: (items: NavigationItem[]) => void;
}

export function NavigationOrderDialog({
  open,
  items,
  isSaving,
  onClose,
  onSave,
}: NavigationOrderDialogProps) {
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
    setDraftItems(next.map((item, sort_order) => ({ ...item, sort_order })));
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
          className="card-editorial flex max-h-[92vh] w-[460px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-start justify-between px-6 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div>
              <p className="label-caps mb-1">Navigation · 排序</p>
              <h3 className="font-display text-[18px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                导航顺序
              </h3>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
                保存后左侧导航栏会按新的顺序显示。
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

          <div className="space-y-3 overflow-auto px-6 py-5">
            {draftItems.map((item, index) => (
              <div
                key={item.key}
                className="flex items-center gap-3 px-4 py-3"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                }}
              >
                <div style={{ color: "var(--color-ink-faint)" }}>
                  <GripVertical size={14} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-[13px]" style={{ color: "var(--color-ink)" }}>
                    {item.label}
                  </div>
                  <div className="mt-1 text-[11px] font-mono tabular-nums" style={{ color: "var(--color-ink-faint)" }}>
                    当前第 {String(index + 1).padStart(2, "0")} 位
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => moveItem(index, -1)}
                    disabled={isSaving || index === 0}
                    className="flex h-8 w-8 items-center justify-center transition-colors disabled:cursor-not-allowed"
                    style={{
                      borderRadius: "var(--radius-md)",
                      border: "1px solid var(--color-hairline)",
                      backgroundColor: "var(--color-surface)",
                      color: index === 0 || isSaving ? "var(--color-ink-faint)" : "var(--color-ink)",
                      opacity: index === 0 || isSaving ? 0.5 : 1,
                    }}
                  >
                    <ArrowUp size={13} />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveItem(index, 1)}
                    disabled={isSaving || index === draftItems.length - 1}
                    className="flex h-8 w-8 items-center justify-center transition-colors disabled:cursor-not-allowed"
                    style={{
                      borderRadius: "var(--radius-md)",
                      border: "1px solid var(--color-hairline)",
                      backgroundColor: "var(--color-surface)",
                      color: index === draftItems.length - 1 || isSaving ? "var(--color-ink-faint)" : "var(--color-ink)",
                      opacity: index === draftItems.length - 1 || isSaving ? 0.5 : 1,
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
              className="btn-ink disabled:opacity-60"
            >
              {isSaving ? (
                <span className="flex items-center gap-2">
                  <Loader2 size={14} className="animate-spin" />
                  保存中...
                </span>
              ) : "保存顺序"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
