"use client";

import { createPortal } from "react-dom";
import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface PortalDropdownOption {
  value: string;
  label: string;
  disabled?: boolean;
}

interface PortalDropdownProps {
  value: string;
  onChange: (value: string) => void;
  options: PortalDropdownOption[];
  placeholder?: string;
  disabled?: boolean;
  hasError?: boolean;
  className?: string;
}

export function PortalDropdown({
  value,
  onChange,
  options,
  placeholder = "请选择",
  disabled = false,
  hasError = false,
  className,
}: PortalDropdownProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelStyle, setPanelStyle] = useState<React.CSSProperties>({});

  function updatePosition() {
    if (!triggerRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    setPanelStyle({
      position: "fixed",
      top: rect.bottom + 4,
      left: rect.left,
      width: rect.width,
      zIndex: 9999,
    });
  }

  function handleToggle() {
    if (disabled) return;
    if (open) {
      setOpen(false);
      return;
    }
    updatePosition();
    setOpen(true);
  }

  useEffect(() => {
    if (!open) return;
    function onMouseDown(event: MouseEvent) {
      if (
        triggerRef.current?.contains(event.target as Node) ||
        panelRef.current?.contains(event.target as Node)
      ) {
        return;
      }
      setOpen(false);
    }
    document.addEventListener("mousedown", onMouseDown);
    return () => document.removeEventListener("mousedown", onMouseDown);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    window.addEventListener("scroll", updatePosition, true);
    window.addEventListener("resize", updatePosition);
    return () => {
      window.removeEventListener("scroll", updatePosition, true);
      window.removeEventListener("resize", updatePosition);
    };
  }, [open]);

  const selected = options.find((item) => item.value === value);
  const label = selected?.label ?? placeholder;

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        onClick={handleToggle}
        disabled={disabled}
        className={cn(
          "flex h-11 w-full items-center justify-between rounded-xl border bg-white px-3 text-sm text-gray-900 transition-colors",
          "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
          open && "border-blue-400 ring-2 ring-blue-500/20",
          hasError ? "border-red-300 bg-red-50" : "border-gray-200",
          disabled && "cursor-not-allowed bg-gray-50 text-gray-400",
          className
        )}
      >
        <span className={cn("truncate", value ? "text-gray-900" : "text-gray-400")}>{label}</span>
        <ChevronDown
          size={14}
          className={cn("ml-2 flex-shrink-0 text-gray-400 transition-transform", open && "rotate-180")}
        />
      </button>

      {open &&
        createPortal(
          <div
            ref={panelRef}
            style={panelStyle}
            className="overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-lg"
          >
            {options.length === 0 ? (
              <div className="px-3 py-2 text-sm text-gray-400">暂无可选项</div>
            ) : (
              options.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  disabled={option.disabled}
                  onMouseDown={() => {
                    if (option.disabled) return;
                    onChange(option.value);
                    setOpen(false);
                  }}
                  className={cn(
                    "flex w-full items-center justify-between px-3 py-2 text-left text-sm transition-colors",
                    option.value === value
                      ? "bg-blue-50 font-medium text-blue-600"
                      : "text-gray-700 hover:bg-gray-50",
                    option.disabled && "cursor-not-allowed text-gray-300 hover:bg-white"
                  )}
                >
                  <span className="truncate">{option.label}</span>
                  {option.value === value && <Check size={13} className="ml-2 flex-shrink-0 text-blue-500" />}
                </button>
              ))
            )}
          </div>,
          document.body
        )}
    </>
  );
}
