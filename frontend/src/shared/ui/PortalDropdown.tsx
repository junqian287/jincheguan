"use client";

import { useDeferredValue, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import * as Select from "@radix-ui/react-select";
import { Check, ChevronDown, Loader2, Plus, Search, X } from "lucide-react";
import { cn } from "@/shared/lib/utils";

const EMPTY_OPTION_VALUE = "__portal_dropdown_empty__";

export interface PortalDropdownOption {
  value: string;
  label: string;
  disabled?: boolean;
  searchText?: string;
}

export interface PortalDropdownPickerColumn {
  key: string;
  header: string;
  className?: string;
  render: (option: PortalDropdownOption) => ReactNode;
}

export interface PortalDropdownPickerActionContext {
  searchInput: string;
}

export interface PortalDropdownPickerConfig {
  title: string;
  description?: string;
  searchPlaceholder?: string;
  emptyText?: string;
  loadingText?: string;
  action?: {
    label: string;
    onClick: (context: PortalDropdownPickerActionContext) => void;
  };
  columns: PortalDropdownPickerColumn[];
}

interface PortalDropdownProps {
  value?: string | null;
  onChange: (value: string) => void;
  options: PortalDropdownOption[];
  placeholder?: string;
  disabled?: boolean;
  hasError?: boolean;
  className?: string;
  loading?: boolean;
  picker?: PortalDropdownPickerConfig;
  onSearchChange?: (value: string) => void;
  onOpenChange?: (open: boolean) => void;
}

export function PortalDropdown({
  value,
  onChange,
  options,
  placeholder = "请选择",
  disabled = false,
  hasError = false,
  className,
  loading = false,
  picker,
  onSearchChange,
  onOpenChange,
}: PortalDropdownProps) {
  if (picker) {
    return (
      <PickerDropdown
        value={value ?? null}
        onChange={onChange}
        options={options}
        placeholder={placeholder}
        disabled={disabled}
        hasError={hasError}
        className={className}
        loading={loading}
        picker={picker}
        onSearchChange={onSearchChange}
        onOpenChange={onOpenChange}
      />
    );
  }

  const currentValue = typeof value === "string" ? value : "";
  const normalizedValue = currentValue === "" ? EMPTY_OPTION_VALUE : currentValue;
  const normalizedOptions = options.map((option) => ({
    ...option,
    value: option.value === "" ? EMPTY_OPTION_VALUE : option.value,
  }));

  return (
    <Select.Root
      value={normalizedValue}
      onValueChange={(nextValue) =>
        onChange(nextValue === EMPTY_OPTION_VALUE ? "" : nextValue)
      }
      disabled={disabled}
    >
      <Select.Trigger
        disabled={disabled}
        className={cn(
          "portal-dropdown-trigger input-ink flex w-full items-center justify-between text-left",
          hasError && "input-ink-error",
          disabled && "cursor-not-allowed opacity-60",
          className
        )}
      >
        <Select.Value
          placeholder={placeholder}
          className={cn("truncate")}
        />
        <Select.Icon asChild>
          <ChevronDown size={13} className="ml-2 flex-shrink-0" style={{ color: "var(--color-ink-faint)" }} />
        </Select.Icon>
      </Select.Trigger>

      <Select.Portal>
        <Select.Content
          position="popper"
          sideOffset={4}
          className="z-[9999] overflow-hidden py-1"
          style={{
            borderRadius: "var(--radius)",
            border: "1px solid var(--color-hairline)",
            backgroundColor: "var(--color-surface)",
            boxShadow: "var(--shadow-sm)",
          }}
        >
          <Select.Viewport className="min-w-[var(--radix-select-trigger-width)]">
            {options.length === 0 ? (
              <div className="px-3 py-2 text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                暂无可选项
              </div>
            ) : (
              normalizedOptions.map((option) => (
                <Select.Item
                  key={option.value}
                  value={option.value}
                  disabled={option.disabled}
                  className={cn(
                    "flex cursor-default items-center justify-between px-3 py-2 text-left text-[13px] outline-none transition-colors",
                    "data-[highlighted]:bg-[var(--color-surface-muted)]",
                    "data-[state=checked]:bg-[var(--color-accent-wash)] data-[state=checked]:text-[var(--color-accent)]",
                    "data-[disabled]:cursor-not-allowed data-[disabled]:opacity-40"
                  )}
                  style={{ color: "var(--color-ink)" }}
                >
                  <Select.ItemText>
                    <span className="truncate">{option.label}</span>
                  </Select.ItemText>
                  <Select.ItemIndicator>
                    <Check size={13} className="ml-2 flex-shrink-0" style={{ color: "var(--color-accent)" }} />
                  </Select.ItemIndicator>
                </Select.Item>
              ))
            )}
          </Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  );
}

function PickerDropdown({
  value,
  onChange,
  options,
  placeholder,
  disabled,
  hasError,
  className,
  loading,
  picker,
  onSearchChange,
  onOpenChange,
}: Required<Pick<PortalDropdownProps, "value" | "onChange" | "options" | "placeholder" | "disabled" | "hasError" | "loading">> &
  Pick<PortalDropdownProps, "className"> & {
    picker: PortalDropdownPickerConfig;
    onSearchChange?: (value: string) => void;
    onOpenChange?: (open: boolean) => void;
  }) {
  const [open, setOpen] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [popoverFrame, setPopoverFrame] = useState<{
    left: number;
    width: number;
    maxHeight: number;
    top?: number;
    bottom?: number;
  } | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const deferredSearchInput = useDeferredValue(searchInput);
  const compactPicker = picker.columns.length === 1;

  const currentValue = typeof value === "string" ? value : "";

  const selectedOption = useMemo(
    () => options.find((option) => option.value === currentValue),
    [currentValue, options]
  );

  const filteredOptions = useMemo(() => {
    if (onSearchChange) return options;
    const keyword = deferredSearchInput.trim().toLocaleLowerCase();
    if (!keyword) return options;

    return options.filter((option) => {
      const searchableText = `${option.label} ${option.searchText ?? ""}`.toLocaleLowerCase();
      return searchableText.includes(keyword);
    });
  }, [deferredSearchInput, onSearchChange, options]);

  useEffect(() => {
    if (open) {
      setSearchInput("");
      onSearchChange?.("");
    }
  }, [onSearchChange, open]);

  useEffect(() => {
    if (!open || !compactPicker) {
      setPopoverFrame(null);
      return;
    }

    function updatePopoverFrame() {
      const rect = triggerRef.current?.getBoundingClientRect();
      if (!rect) return;

      const viewportPadding = 16;
      const gap = 4;
      const viewportWidth = window.innerWidth;
      const viewportHeight = window.innerHeight;
      const width = Math.min(Math.max(rect.width, 288), viewportWidth - viewportPadding * 2);
      const left = Math.min(
        Math.max(viewportPadding, rect.left),
        Math.max(viewportPadding, viewportWidth - viewportPadding - width)
      );
      const spaceBelow = viewportHeight - rect.bottom - gap - viewportPadding;
      const spaceAbove = rect.top - gap - viewportPadding;
      const placeBelow = spaceBelow >= 220 || spaceBelow >= spaceAbove;
      const availableHeight = placeBelow ? spaceBelow : spaceAbove;

      setPopoverFrame({
        left,
        width,
        maxHeight: Math.max(120, Math.min(360, availableHeight)),
        ...(placeBelow
          ? { top: rect.bottom + gap }
          : { bottom: viewportHeight - rect.top + gap }),
      });
    }

    updatePopoverFrame();
    window.addEventListener("resize", updatePopoverFrame);
    window.addEventListener("scroll", updatePopoverFrame, true);
    return () => {
      window.removeEventListener("resize", updatePopoverFrame);
      window.removeEventListener("scroll", updatePopoverFrame, true);
    };
  }, [compactPicker, open]);

  useEffect(() => {
    if (!open) return;

    function handleEscape(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      setOpen(false);
      onOpenChange?.(false);
    }

    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, [onOpenChange, open]);

  function handleOpen(nextOpen: boolean) {
    setOpen(nextOpen);
    onOpenChange?.(nextOpen);
  }

  function handleSelectOption(option: PortalDropdownOption) {
    if (option.disabled) return;
    onChange(option.value);
    handleOpen(false);
  }

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        onClick={() => handleOpen(true)}
        aria-expanded={open}
        aria-haspopup="dialog"
        className={cn(
          "portal-dropdown-trigger portal-picker-trigger input-ink flex w-full items-center justify-between text-left",
          hasError && "input-ink-error",
          disabled && "cursor-not-allowed opacity-60",
          className
        )}
      >
        <span
          className="truncate text-left"
          style={{ color: selectedOption ? "var(--color-ink)" : "var(--color-ink-faint)" }}
        >
          {selectedOption?.label || placeholder}
        </span>
        <span
          className="ml-2 flex h-5 w-5 flex-shrink-0 items-center justify-center"
          style={{
            color: disabled ? "var(--color-ink-faint)" : "var(--color-ink-muted)",
          }}
        >
          <Search size={14} strokeWidth={1.8} />
        </span>
      </button>

      {open
        ? createPortal(
          compactPicker ? (
            <>
              <div className="fixed inset-0 z-[109]" onClick={() => handleOpen(false)} />
              {popoverFrame ? (
                <div
                  role="dialog"
                  aria-label={picker.title}
                  data-picker-presentation="compact"
                  className="fixed z-[110] flex flex-col overflow-hidden border border-[var(--color-hairline)] bg-[var(--color-surface)]"
                  style={{
                    left: popoverFrame.left,
                    width: popoverFrame.width,
                    maxHeight: popoverFrame.maxHeight,
                    top: popoverFrame.top,
                    bottom: popoverFrame.bottom,
                    borderRadius: "var(--radius)",
                    boxShadow: "var(--shadow-sm)",
                  }}
                >
                  {picker.description ? (
                    <p
                      className="px-3 pt-3 text-[12px]"
                      style={{ color: "var(--color-ink-muted)" }}
                    >
                      {picker.description}
                    </p>
                  ) : null}
                  <div
                    className="p-2"
                    style={{ borderBottom: "1px solid var(--color-hairline)" }}
                  >
                    <label className="relative block">
                      <Search
                        size={14}
                        className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                        style={{ color: "var(--color-ink-faint)" }}
                      />
                      <input
                        autoFocus
                        value={searchInput}
                        onChange={(event) => {
                          const nextValue = event.target.value;
                          setSearchInput(nextValue);
                          onSearchChange?.(nextValue);
                        }}
                        placeholder={picker.searchPlaceholder ?? `搜索${picker.title}`}
                        className="input-ink h-8 w-full pr-9"
                      />
                    </label>
                  </div>

                  <div role="listbox" className="min-h-0 flex-1 overflow-auto py-1">
                    {loading && options.length === 0 ? (
                      <CompactPickerEmptyState
                        icon={<Loader2 size={15} className="animate-spin" />}
                        text={picker.loadingText ?? "数据加载中..."}
                      />
                    ) : filteredOptions.length > 0 ? (
                      filteredOptions.map((option) => {
                        const selected = option.value === value;
                        return (
                          <button
                            key={option.value}
                            type="button"
                            role="option"
                            aria-selected={selected}
                            disabled={option.disabled}
                            onClick={() => handleSelectOption(option)}
                            className={cn(
                              "flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-[13px] transition-colors",
                              "hover:bg-[var(--color-surface-muted)] focus-visible:bg-[var(--color-surface-muted)] focus-visible:outline-none",
                              selected && "bg-[var(--color-accent-wash)]",
                              option.disabled && "cursor-not-allowed opacity-40"
                            )}
                            style={{ color: "var(--color-ink)" }}
                          >
                            <span className="min-w-0 flex-1 truncate">
                              {picker.columns[0]?.render(option) ?? option.label}
                            </span>
                            {selected ? (
                              <Check
                                size={14}
                                className="shrink-0"
                                style={{ color: "var(--color-accent)" }}
                              />
                            ) : null}
                          </button>
                        );
                      })
                    ) : (
                      <CompactPickerEmptyState text={picker.emptyText ?? "没有匹配项"} />
                    )}
                  </div>

                  {picker.action ? (
                    <div className="p-2" style={{ borderTop: "1px solid var(--color-hairline)" }}>
                      <button
                        type="button"
                        onClick={() => {
                          handleOpen(false);
                          picker.action?.onClick({ searchInput: searchInput.trim() });
                        }}
                        className="btn-ghost flex w-full justify-start"
                      >
                        <Plus size={14} />
                        {picker.action.label}
                      </button>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </>
          ) : (
          <div className="fixed inset-0 z-[110] flex items-center justify-center bg-black/20 px-4 py-8">
            <div
              className="absolute inset-0"
              onClick={() => handleOpen(false)}
            />

            <div
              className="relative flex max-h-[80vh] w-full max-w-5xl flex-col overflow-hidden border border-[var(--color-hairline)] bg-[var(--color-surface)]"
              style={{
                borderRadius: "var(--radius)",
                boxShadow: "var(--shadow-sm)",
              }}
            >
              <div
                className="flex items-start justify-between gap-4 px-6 py-5"
                style={{
                  borderBottom: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface-muted)",
                }}
              >
                <div>
                  <h3 className="text-[15px] font-semibold" style={{ color: "var(--color-ink)" }}>
                    {picker.title}
                  </h3>
                  {picker.description ? (
                    <p className="mt-1 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
                      {picker.description}
                    </p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => handleOpen(false)}
                  className="btn-ghost p-2"
                  style={{ color: "var(--color-ink-muted)" }}
                  aria-label="关闭选择弹窗"
                >
                  <X size={16} />
                </button>
              </div>

              <div
                className="px-6 py-4"
                style={{
                  borderBottom: "1px solid var(--color-hairline)",
                  backgroundColor: "var(--color-surface)",
                }}
              >
                <div className="flex items-center gap-3">
                  <label className="relative block flex-1">
                    <Search
                      size={14}
                      className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                      style={{ color: "var(--color-ink-faint)" }}
                    />
                    <input
                      value={searchInput}
                      onChange={(event) => {
                        const nextValue = event.target.value;
                        setSearchInput(nextValue);
                        onSearchChange?.(nextValue);
                      }}
                      placeholder={picker.searchPlaceholder ?? `搜索${picker.title}`}
                      className="input-ink w-full pr-9"
                    />
                  </label>
                  {picker.action ? (
                    <button
                      type="button"
                      onClick={() => {
                        handleOpen(false);
                        picker.action?.onClick({ searchInput: searchInput.trim() });
                      }}
                      className="btn-outline"
                    >
                      <Plus size={14} />
                      {picker.action.label}
                    </button>
                  ) : null}
                </div>
              </div>

              <div className="flex-1 overflow-auto px-6 py-5">
                {loading && options.length === 0 ? (
                  <PickerEmptyState
                    icon={<Loader2 size={16} className="animate-spin" />}
                    text={picker.loadingText ?? "数据加载中..."}
                  />
                ) : filteredOptions.length > 0 ? (
                  <div
                    className="overflow-hidden"
                    style={{
                      borderRadius: "var(--radius)",
                      border: "1px solid var(--color-hairline)",
                      backgroundColor: "var(--color-surface)",
                    }}
                  >
                    <div className="overflow-auto">
                      <table className="min-w-[720px] w-full border-collapse">
                        <thead
                          className="sticky top-0 z-10"
                          style={{ backgroundColor: "var(--color-surface-muted)" }}
                        >
                          <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                            {picker.columns.map((column) => (
                              <th
                                key={column.key}
                                className={cn(
                                  "px-4 py-3 text-left label-caps whitespace-nowrap",
                                  column.className
                                )}
                              >
                                {column.header}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {filteredOptions.map((option) => {
                            const selected = option.value === value;
                            return (
                              <tr
                                key={option.value}
                                tabIndex={option.disabled ? -1 : 0}
                                onClick={() => handleSelectOption(option)}
                                onKeyDown={(event) => {
                                  if (event.key !== "Enter" && event.key !== " ") return;
                                  event.preventDefault();
                                  handleSelectOption(option);
                                }}
                                className="transition-colors"
                                style={{
                                  borderTop: "1px solid var(--color-hairline)",
                                  backgroundColor: selected ? "var(--color-accent-wash)" : "transparent",
                                  cursor: option.disabled ? "not-allowed" : "pointer",
                                  opacity: option.disabled ? 0.5 : 1,
                                }}
                                onMouseEnter={(e) => {
                                  if (!selected && !option.disabled) {
                                    e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                                  }
                                }}
                                onMouseLeave={(e) => {
                                  if (!selected && !option.disabled) {
                                    e.currentTarget.style.backgroundColor = "transparent";
                                  }
                                }}
                              >
                                {picker.columns.map((column) => (
                                  <td
                                    key={column.key}
                                    className={cn("px-4 py-3 text-[13px] align-middle", column.className)}
                                    style={{ color: "var(--color-ink-muted)" }}
                                  >
                                    {column.render(option)}
                                  </td>
                                ))}
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ) : (
                  <PickerEmptyState text={picker.emptyText ?? "没有匹配项"} />
                )}
              </div>
            </div>
          </div>
          ),
          document.body
        )
        : null}
    </>
  );
}

function CompactPickerEmptyState({
  text,
  icon,
}: {
  text: string;
  icon?: ReactNode;
}) {
  return (
    <div
      className="flex min-h-20 items-center justify-center gap-2 px-3 py-5 text-[12.5px]"
      style={{ color: "var(--color-ink-faint)" }}
    >
      {icon}
      <span>{text}</span>
    </div>
  );
}

function PickerEmptyState({
  text,
  icon,
}: {
  text: string;
  icon?: ReactNode;
}) {
  return (
    <div
      className="flex min-h-[280px] flex-col items-center justify-center gap-3 text-[12.5px]"
      style={{
        borderRadius: "var(--radius-lg)",
        border: "1px dashed var(--color-hairline)",
        backgroundColor: "var(--color-surface-muted)",
        color: "var(--color-ink-faint)",
      }}
    >
      {icon ?? (
        <div
          className="flex h-9 w-9 items-center justify-center"
          style={{
            borderRadius: "var(--radius-full)",
            backgroundColor: "var(--color-surface)",
            color: "var(--color-ink-faint)",
            boxShadow: "var(--shadow-sm)",
          }}
        >
          <Search size={14} />
        </div>
      )}
      <span>{text}</span>
    </div>
  );
}
