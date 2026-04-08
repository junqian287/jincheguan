"use client";

import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, GripVertical, Loader2, X } from "lucide-react";
import type { VehicleTypeOrderItem } from "@/types/vehicle";
import { cn } from "@/lib/utils";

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
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={() => !isSaving && onClose()} />
      <div className="relative w-[460px] max-w-[calc(100vw-2rem)] rounded-2xl bg-white shadow-2xl border border-gray-100 overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
          <div>
            <h3 className="text-base font-semibold text-gray-900">车型分类顺序</h3>
            <p className="text-sm text-gray-500 mt-1">调整后三轮车分组、筛选项和编辑表单会同步更新。</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isSaving}
            className="w-8 h-8 rounded-full hover:bg-gray-100 flex items-center justify-center text-gray-400"
          >
            <X size={16} />
          </button>
        </div>

        <div className="px-6 py-5 space-y-3">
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
                <div className="text-xs text-gray-400 mt-1">当前第 {index + 1} 位</div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => moveItem(index, -1)}
                  disabled={isSaving || index === 0}
                  className={cn(
                    "w-9 h-9 rounded-xl border flex items-center justify-center transition-colors",
                    index === 0 || isSaving
                      ? "border-gray-200 text-gray-300 cursor-not-allowed bg-white"
                      : "border-gray-200 text-gray-600 bg-white hover:bg-gray-100"
                  )}
                >
                  <ArrowUp size={14} />
                </button>
                <button
                  type="button"
                  onClick={() => moveItem(index, 1)}
                  disabled={isSaving || index === draftItems.length - 1}
                  className={cn(
                    "w-9 h-9 rounded-xl border flex items-center justify-center transition-colors",
                    index === draftItems.length - 1 || isSaving
                      ? "border-gray-200 text-gray-300 cursor-not-allowed bg-white"
                      : "border-gray-200 text-gray-600 bg-white hover:bg-gray-100"
                  )}
                >
                  <ArrowDown size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>

        <div className="flex justify-end gap-3 px-6 py-4 border-t border-gray-100 bg-gray-50/70">
          <button
            type="button"
            onClick={onClose}
            disabled={isSaving}
            className="h-10 px-4 rounded-xl border border-gray-200 text-sm text-gray-600 bg-white hover:bg-gray-50 transition-colors disabled:opacity-50"
          >
            取消
          </button>
          <button
            type="button"
            onClick={() => onSave(draftItems.map((item, index) => ({ ...item, sort_order: index })))}
            disabled={isSaving}
            className="h-10 px-4 rounded-xl text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 transition-colors disabled:opacity-60"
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
  );
}
