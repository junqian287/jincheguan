"use client";

import { useDeferredValue, useEffect, useMemo, useState, type ReactNode } from "react";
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

export interface PortalDropdownPickerConfig {
  title: string;
  description?: string;
  searchPlaceholder?: string;
  emptyText?: string;
  loadingText?: string;
  action?: {
    label: string;
    onClick: () => void;
  };
  columns: PortalDropdownPickerColumn[];
}

interface PortalDropdownProps {
  value: string;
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
        value={value}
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

  const normalizedValue = value === "" ? EMPTY_OPTION_VALUE : value;
  const normalizedOptions = options.map((option) => ({
    ...option,
    value: option.value === "" ? EMPTY_OPTION_VALUE : option.value,
  }));

  return (
    <Select.Root
      value={normalizedValue || undefined}
      onValueChange={(nextValue) =>
        onChange(nextValue === EMPTY_OPTION_VALUE ? "" : nextValue)
      }
      disabled={disabled}
    >
      <Select.Trigger
        disabled={disabled}
        className={cn(
          "flex h-11 w-full items-center justify-between rounded-xl border bg-white px-3 text-sm text-gray-900 transition-colors",
          "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
          hasError ? "border-red-300 bg-red-50" : "border-gray-200",
          "group",
          disabled && "cursor-not-allowed bg-gray-50 text-gray-400",
          className
        )}
      >
        <Select.Value
          placeholder={placeholder}
          className={cn("truncate", value ? "text-gray-900" : "text-gray-400")}
        />
        <Select.Icon asChild>
          <ChevronDown size={14} className="ml-2 flex-shrink-0 text-gray-400" />
        </Select.Icon>
      </Select.Trigger>

      <Select.Portal>
        <Select.Content
          position="popper"
          sideOffset={4}
          className="z-[9999] overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-lg"
        >
          <Select.Viewport className="min-w-[var(--radix-select-trigger-width)]">
            {options.length === 0 ? (
              <div className="px-3 py-2 text-sm text-gray-400">暂无可选项</div>
            ) : (
              normalizedOptions.map((option) => (
                <Select.Item
                  key={option.value}
                  value={option.value}
                  disabled={option.disabled}
                  className={cn(
                    "flex cursor-default items-center justify-between px-3 py-2 text-left text-sm outline-none transition-colors",
                    "data-[highlighted]:bg-gray-50 data-[highlighted]:text-gray-700",
                    "data-[state=checked]:bg-blue-50 data-[state=checked]:font-medium data-[state=checked]:text-blue-600",
                    "data-[disabled]:cursor-not-allowed data-[disabled]:text-gray-300"
                  )}
                >
                  <Select.ItemText>
                    <span className="truncate">{option.label}</span>
                  </Select.ItemText>
                  <Select.ItemIndicator>
                    <Check size={13} className="ml-2 flex-shrink-0 text-blue-500" />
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
  const deferredSearchInput = useDeferredValue(searchInput);

  const selectedOption = useMemo(
    () => options.find((option) => option.value === value),
    [options, value]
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
        type="button"
        disabled={disabled}
        onClick={() => handleOpen(true)}
        className={cn(
          "flex h-11 w-full items-center justify-between rounded-xl border bg-white px-3 text-sm text-gray-900 transition-colors",
          "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
          hasError ? "border-red-300 bg-red-50" : "border-gray-200",
          disabled && "cursor-not-allowed bg-gray-50 text-gray-400",
          className
        )}
      >
        <span className={cn("truncate text-left", selectedOption ? "text-gray-900" : "text-gray-400")}>
          {selectedOption?.label || placeholder}
        </span>
        <span
          className={cn(
            "ml-2 flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full border bg-white",
            disabled
              ? "border-gray-200 text-gray-300"
              : "border-gray-200 text-gray-400 transition-colors group-hover:border-blue-200 group-hover:text-blue-600"
          )}
        >
          <Plus size={13} />
        </span>
      </button>

      {open
        ? createPortal(
          <div className="fixed inset-0 z-[110] flex items-center justify-center px-4 py-8">
            <div
              className="absolute inset-0 bg-black/40 backdrop-blur-sm"
              onClick={() => handleOpen(false)}
            />

            <div className="relative flex max-h-[80vh] w-full max-w-5xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
              <div className="flex items-start justify-between gap-4 border-b border-gray-100 px-6 py-5">
                <div>
                  <h3 className="text-lg font-semibold text-gray-900">{picker.title}</h3>
                  {picker.description ? (
                    <p className="mt-1 text-sm text-gray-500">{picker.description}</p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => handleOpen(false)}
                  className="flex h-9 w-9 items-center justify-center rounded-full text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
                  aria-label="关闭选择弹窗"
                >
                  <X size={16} />
                </button>
              </div>

              <div className="border-b border-gray-100 px-6 py-5">
                <div className="flex items-center gap-3">
                  <label className="relative block flex-1">
                    <Search
                      size={15}
                      className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"
                    />
                    <input
                      value={searchInput}
                      onChange={(event) => {
                        const nextValue = event.target.value;
                        setSearchInput(nextValue);
                        onSearchChange?.(nextValue);
                      }}
                      placeholder={picker.searchPlaceholder ?? `搜索${picker.title}`}
                      className="w-full rounded-xl border border-gray-200 bg-white py-2.5 pl-9 pr-3 text-sm transition-colors focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                    />
                  </label>
                  {picker.action ? (
                    <button
                      type="button"
                      onClick={() => {
                        handleOpen(false);
                        picker.action?.onClick();
                      }}
                      className="inline-flex h-11 items-center gap-2 rounded-xl border border-gray-200 bg-white px-4 text-sm font-medium text-gray-700 transition hover:bg-gray-50"
                    >
                      <Plus size={15} />
                      {picker.action.label}
                    </button>
                  ) : null}
                </div>
              </div>

              <div className="flex-1 overflow-auto px-6 py-5">
                {loading && options.length === 0 ? (
                  <PickerEmptyState
                    icon={<Loader2 size={18} className="animate-spin" />}
                    text={picker.loadingText ?? "数据加载中..."}
                  />
                ) : filteredOptions.length > 0 ? (
                  <div className="overflow-hidden rounded-2xl border border-gray-200 bg-white">
                    <div className="overflow-auto">
                      <table className="min-w-[720px] w-full border-collapse">
                        <thead className="sticky top-0 z-10 bg-gray-50/95 backdrop-blur">
                          <tr className="border-b border-gray-200">
                            {picker.columns.map((column) => (
                              <th
                                key={column.key}
                                className={cn(
                                  "px-4 py-3 text-left text-xs font-medium text-gray-500 whitespace-nowrap",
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
                                className={cn(
                                  "border-b border-gray-100 transition-colors last:border-b-0",
                                  option.disabled
                                    ? "cursor-not-allowed bg-gray-50 text-gray-400"
                                    : "cursor-pointer hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-blue-200",
                                  selected && "bg-blue-50/80 hover:bg-blue-50"
                                )}
                              >
                                {picker.columns.map((column) => (
                                  <td
                                    key={column.key}
                                    className={cn("px-4 py-3 text-sm text-gray-700 align-middle", column.className)}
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
          </div>,
          document.body
        )
        : null}
    </>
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
    <div className="flex min-h-[280px] flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-gray-200 bg-gray-50/70 text-sm text-gray-400">
      {icon ?? (
        <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white text-gray-300 shadow-sm">
          <Search size={16} />
        </div>
      )}
      <span>{text}</span>
    </div>
  );
}
