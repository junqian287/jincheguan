"use client";

import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Check, ImageIcon, Search, X } from "lucide-react";
import Image from "next/image";
import {
  VEHICLE_IMAGE_CATEGORIES,
  VEHICLE_IMAGE_LIBRARY,
  type VehicleImageCategory,
  type VehicleImageLibraryItem,
} from "@/features/catalog/inventory/data/vehicleImageLibrary";
import { cn } from "@/shared/lib/utils";

interface VehicleImageLibraryDialogProps {
  open: boolean;
  onClose: () => void;
  onSelect: (image: VehicleImageLibraryItem) => void;
  selectedImageUrl?: string | null;
  initialCategory?: VehicleImageCategory | "全部";
}

const ALL_CATEGORY = "全部" as const;

export function VehicleImageLibraryDialog({
  open,
  onClose,
  onSelect,
  selectedImageUrl,
  initialCategory = ALL_CATEGORY,
}: VehicleImageLibraryDialogProps) {
  const [category, setCategory] = useState<VehicleImageCategory | typeof ALL_CATEGORY>(
    initialCategory
  );
  const [searchInput, setSearchInput] = useState("");

  useEffect(() => {
    if (!open) return;
    setCategory(initialCategory);
    setSearchInput("");
  }, [initialCategory, open]);

  const filteredImages = useMemo(() => {
    const keyword = searchInput.trim().toLocaleLowerCase();
    return VEHICLE_IMAGE_LIBRARY.filter((image) => {
      if (category !== ALL_CATEGORY && image.category !== category) return false;
      if (!keyword) return true;
      return `${image.name} ${image.category}`.toLocaleLowerCase().includes(keyword);
    });
  }, [category, searchInput]);

  if (!open) return null;

  return createPortal(
    <div className="fixed inset-0 z-[120] flex items-center justify-center px-4 py-8">
      <div
        className="absolute inset-0 backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={onClose}
      />

      <div
        className="card-editorial relative flex max-h-[88vh] w-full max-w-5xl flex-col overflow-hidden animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-start justify-between gap-4 px-6 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              选择车型图片
            </h3>
            <p className="mt-1 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
              系统内置金彭官网车型封面，共 {VEHICLE_IMAGE_LIBRARY.length} 张。
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="btn-ghost p-2"
            style={{ color: "var(--color-ink-muted)" }}
            aria-label="关闭车型图片库"
          >
            <X size={16} />
          </button>
        </div>

        <div
          className="space-y-4 px-6 py-4"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <label className="relative block">
            <Search
              size={14}
              className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
              style={{ color: "var(--color-ink-faint)" }}
            />
            <input
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="搜索车型名称"
              className="input-ink w-full pr-9"
              autoFocus
            />
          </label>

          <div className="flex flex-wrap gap-2" aria-label="车型图片分类">
            {[ALL_CATEGORY, ...VEHICLE_IMAGE_CATEGORIES].map((option) => {
              const selected = category === option;
              const count = option === ALL_CATEGORY
                ? VEHICLE_IMAGE_LIBRARY.length
                : VEHICLE_IMAGE_LIBRARY.filter((image) => image.category === option).length;

              return (
                <button
                  key={option}
                  type="button"
                  onClick={() => setCategory(option)}
                  aria-pressed={selected}
                  className={cn(
                    "inline-flex h-8 items-center gap-1.5 px-3 text-[12px] font-medium transition-colors",
                    selected ? "btn-ink" : "btn-outline"
                  )}
                >
                  {option}
                  <span className="tabular-nums opacity-65">{count}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex-1 overflow-auto px-6 py-5">
          {filteredImages.length > 0 ? (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
              {filteredImages.map((image) => {
                const selected = selectedImageUrl === image.imageUrl;

                return (
                  <button
                    key={image.id}
                    type="button"
                    onClick={() => {
                      onSelect(image);
                      onClose();
                    }}
                    className="group overflow-hidden text-left transition-colors"
                    style={{
                      borderRadius: "var(--radius-lg)",
                      border: `1px solid ${selected ? "var(--color-ink)" : "var(--color-hairline)"}`,
                      backgroundColor: selected ? "var(--color-accent-wash)" : "var(--color-surface)",
                    }}
                    aria-label={`选择${image.name}车型图片`}
                  >
                    <span
                      className="relative block aspect-square overflow-hidden"
                      style={{ backgroundColor: "var(--color-surface-muted)" }}
                    >
                      <Image
                        src={image.imageUrl}
                        alt={image.name}
                        fill
                        sizes="(max-width: 640px) 50vw, (max-width: 1024px) 33vw, 220px"
                        className="object-contain p-3 transition-opacity group-hover:opacity-90"
                        unoptimized
                      />
                      {selected ? (
                        <span
                          className="absolute right-2 top-2 flex h-6 w-6 items-center justify-center"
                          style={{
                            borderRadius: "var(--radius-full)",
                            backgroundColor: "var(--color-ink)",
                            color: "var(--color-canvas)",
                          }}
                        >
                          <Check size={13} />
                        </span>
                      ) : null}
                    </span>
                    <span className="flex items-center justify-between gap-2 px-3 py-2.5">
                      <span className="truncate text-[12.5px] font-medium" style={{ color: "var(--color-ink)" }}>
                        {image.name}
                      </span>
                      <span className="shrink-0 text-[11px]" style={{ color: "var(--color-ink-faint)" }}>
                        {image.category}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
          ) : (
            <div
              className="flex min-h-56 flex-col items-center justify-center gap-2"
              style={{ color: "var(--color-ink-faint)" }}
            >
              <ImageIcon size={22} />
              <span className="text-[12.5px]">没有匹配的车型图片</span>
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
