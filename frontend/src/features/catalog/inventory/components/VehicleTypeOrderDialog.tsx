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
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={() => !isSaving && onClose()} />
      <div className="relative flex min-h-full items-center justify-center">
        <div className="relative flex max-h-[92vh] w-[460px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-2xl">
          <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
            <div>
              <h3 className="text-base font-semibold text-gray-900">车型分类顺序</h3>
              <p className="mt-1 text-sm text-gray-500">调整后三轮车分组、筛选项和编辑表单会同步更新。</p>
            </div>
            <button
              type="button"
              onClick={onClose}
              disabled={isSaving}
              className="flex h-8 w-8 items-center justify-center rounded-full text-gray-400 hover:bg-gray-100"
            >
              <X size={16} />
            </button>
          </div>

          <div className="space-y-3 overflow-auto px-6 py-5">
            {draftItems.map((item, index) => (
              <div
                key={item.key}
                className="flex items-center gap-3 rounded-xl border border-gray-200 bg-gray-50/70 px-4 py-3"
              >
                <div className="text-gray-300">
                  <GripVertical size={16} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-gray-800">{item.label}</div>
                  <div className="mt-1 text-xs text-gray-400">当前第 {index + 1} 位</div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => moveItem(index, -1)}
                    disabled={isSaving || index === 0}
                    className={cn(
                      "flex h-9 w-9 items-center justify-center rounded-xl border transition-colors",
                      index === 0 || isSaving
                        ? "cursor-not-allowed border-gray-200 bg-white text-gray-300"
                        : "border-gray-200 bg-white text-gray-600 hover:bg-gray-100"
                    )}
                  >
                    <ArrowUp size={14} />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveItem(index, 1)}
                    disabled={isSaving || index === draftItems.length - 1}
                    className={cn(
                      "flex h-9 w-9 items-center justify-center rounded-xl border transition-colors",
                      index === draftItems.length - 1 || isSaving
                        ? "cursor-not-allowed border-gray-200 bg-white text-gray-300"
                        : "border-gray-200 bg-white text-gray-600 hover:bg-gray-100"
                    )}
                  >
                    <ArrowDown size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="flex justify-end gap-3 border-t border-gray-100 bg-gray-50/70 px-6 py-4">
            <button
              type="button"
              onClick={onClose}
              disabled={isSaving}
              className="h-10 rounded-xl border border-gray-200 bg-white px-4 text-sm text-gray-600 transition-colors hover:bg-gray-50 disabled:opacity-50"
            >
              取消
            </button>
            <button
              type="button"
              onClick={() => onSave(draftItems.map((item, index) => ({ ...item, sort_order: index })))}
              disabled={isSaving}
              className="h-10 rounded-xl bg-blue-600 px-4 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:opacity-60"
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
