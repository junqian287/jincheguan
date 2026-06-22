"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { isValidColorName, normalizeColor } from "@/features/catalog/color-groups/lib/colorValidation";
import { cn } from "@/shared/lib/utils";

type AddColorResult =
  | { ok: true; color: string; colors: string[] }
  | { ok: false; error: string };

export function mergeColorLists(baseColors: string[], addedColors: string[]) {
  const merged: string[] = [];
  const seen = new Set<string>();

  [...baseColors, ...addedColors].forEach((rawColor) => {
    const color = normalizeColor(rawColor);
    if (!color) return;

    const key = color.toLocaleLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    merged.push(color);
  });

  return merged;
}

export function addColorToList(colors: string[], rawValue: string): AddColorResult {
  const color = normalizeColor(rawValue);
  if (!color) {
    return { ok: false, error: "请输入颜色名称" };
  }

  if (!isValidColorName(color)) {
    return { ok: false, error: "请输入颜色名称，例如白色、冰沙绿、冰沙绿/奶白" };
  }

  if (colors.some((item) => item.toLocaleLowerCase() === color.toLocaleLowerCase())) {
    return { ok: false, error: `颜色“${color}”重复，请检查` };
  }

  return { ok: true, color, colors: [...colors, color] };
}

interface ColorTagEditorProps {
  colors: string[];
  onChange: (colors: string[]) => void;
  disabled?: boolean;
  inputPlaceholder?: string;
  emptyText?: string;
  addButtonLabel?: string;
  className?: string;
  listClassName?: string;
  onValidChange?: () => void;
}

export function ColorTagEditor({
  colors,
  onChange,
  disabled = false,
  inputPlaceholder = "例如：冰川蓝",
  emptyText = "暂未添加颜色。",
  addButtonLabel = "添加",
  className,
  listClassName,
  onValidChange,
}: ColorTagEditorProps) {
  const [colorInput, setColorInput] = useState("");
  const [error, setError] = useState<string | null>(null);

  function handleAddColor() {
    if (disabled) return;

    const result = addColorToList(colors, colorInput);
    if (!result.ok) {
      setError(result.error);
      return;
    }

    onChange(result.colors);
    setColorInput("");
    setError(null);
    onValidChange?.();
  }

  function handleRemoveColor(color: string) {
    if (disabled) return;
    onChange(colors.filter((item) => item !== color));
    setError(null);
    onValidChange?.();
  }

  return (
    <div className={cn("space-y-3", className)}>
      <div className="flex gap-2">
        <input
          value={colorInput}
          onChange={(event) => {
            setColorInput(event.target.value);
            if (error) setError(null);
          }}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            handleAddColor();
          }}
          disabled={disabled}
          className={cn("input-ink w-full", disabled && "cursor-not-allowed opacity-60")}
          placeholder={inputPlaceholder}
        />
        <button
          type="button"
          onClick={handleAddColor}
          disabled={disabled || !colorInput.trim()}
          className={cn(
            "btn-ink flex-shrink-0",
            (disabled || !colorInput.trim()) && "cursor-not-allowed opacity-40"
          )}
        >
          {addButtonLabel}
        </button>
      </div>

      {error ? (
        <p className="text-[12px]" style={{ color: "var(--color-danger)" }}>
          {error}
        </p>
      ) : null}

      <div
        className={cn("min-h-24 px-4 py-4", listClassName)}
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
                  onClick={() => handleRemoveColor(color)}
                  disabled={disabled}
                  aria-label={`删除颜色 ${color}`}
                  className={cn("transition-colors", disabled && "cursor-not-allowed opacity-50")}
                  style={{ color: "var(--color-ink-faint)" }}
                >
                  <X size={13} />
                </button>
              </span>
            ))}
          </div>
        ) : (
          <p className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
            {emptyText}
          </p>
        )}
      </div>
    </div>
  );
}
