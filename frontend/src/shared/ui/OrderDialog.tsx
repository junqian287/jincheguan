import type { ReactNode } from "react";
import { X } from "lucide-react";

import { cn } from "@/shared/lib/utils";

type OrderDialogWidth = "standard" | "wide" | "narrow";
type OrderDialogHeight = "standard" | "tall" | "auto";
export type OrderDialogPresentation = "dialog" | "page";

const widthClassName: Record<OrderDialogWidth, string> = {
  standard: "max-w-[1240px]",
  wide: "max-w-[1320px]",
  narrow: "max-w-6xl",
};

const heightClassName: Record<OrderDialogHeight, string> = {
  standard: "h-[88vh]",
  tall: "h-[92vh]",
  auto: "max-h-[92vh]",
};

type OrderDialogShellProps = {
  children: ReactNode;
  width?: OrderDialogWidth;
  height?: OrderDialogHeight;
  presentation?: OrderDialogPresentation;
  className?: string;
  onOverlayClick?: () => void;
};

export function OrderDialogShell({
  children,
  width = "standard",
  height = "standard",
  presentation = "dialog",
  className,
  onOverlayClick,
}: OrderDialogShellProps) {
  if (presentation === "page") {
    return (
      <div
        data-presentation="page"
        className={cn("order-dialog-shell flex h-full min-h-0 w-full flex-col overflow-hidden", className)}
      >
        {children}
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6">
      <div
        className="absolute inset-0"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={onOverlayClick}
      />
      <div
        className={cn(
          "order-dialog-shell card-editorial relative z-10 flex w-full flex-col overflow-hidden animate-fade-in-up",
          widthClassName[width],
          heightClassName[height],
          className
        )}
        data-presentation="dialog"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        {children}
      </div>
    </div>
  );
}

type OrderDialogHeaderProps = {
  title: ReactNode;
  eyebrow?: ReactNode;
  description?: ReactNode;
  status?: ReactNode;
  statusClassName?: string;
  actions?: ReactNode;
  onClose: () => void;
  showClose?: boolean;
  closeLabel?: string;
  className?: string;
};

export function OrderDialogHeader({
  title,
  eyebrow,
  description,
  status,
  statusClassName,
  actions,
  onClose,
  showClose = true,
  closeLabel = "关闭",
  className,
}: OrderDialogHeaderProps) {
  return (
    <div
      className={cn("order-dialog-header flex items-start justify-between gap-4 px-6 py-5", className)}
    >
      <div className="min-w-0">
        {eyebrow ? (
          <p className="label-caps mb-1" style={{ color: "var(--color-ink-muted)" }}>
            {eyebrow}
          </p>
        ) : null}
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          <h3 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
            {title}
          </h3>
          {status ? <span className={statusClassName}>{status}</span> : null}
        </div>
        {description ? (
          <p className="mt-1 text-[12.5px]" style={{ color: "var(--color-ink-muted)" }}>
            {description}
          </p>
        ) : null}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {actions}
        {showClose ? (
          <button
            onClick={onClose}
            className="btn-ghost p-2"
            style={{ color: "var(--color-ink-muted)" }}
            aria-label={closeLabel}
          >
            <X size={16} />
          </button>
        ) : null}
      </div>
    </div>
  );
}

type OrderDialogBodyProps = {
  children: ReactNode;
  className?: string;
};

export function OrderDialogBody({ children, className }: OrderDialogBodyProps) {
  return <div className={cn("order-dialog-body flex-1 overflow-auto px-6 py-4", className)}>{children}</div>;
}

type OrderDialogInfoSectionProps = {
  children: ReactNode;
  className?: string;
};

export function OrderDialogInfoSection({ children, className }: OrderDialogInfoSectionProps) {
  return (
    <section className={cn("order-info-section px-4 py-3", className)}>{children}</section>
  );
}

type OrderDialogSectionProps = {
  title: ReactNode;
  subtitle?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
};

export function OrderDialogSection({
  title,
  subtitle,
  action,
  children,
  className,
  bodyClassName,
}: OrderDialogSectionProps) {
  return (
    <section className={cn("order-section flex min-h-[520px] flex-col overflow-hidden", className)}>
      <div
        className="order-section-header flex items-center justify-between gap-4 px-5 py-3"
      >
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex shrink-0 items-center gap-2">
            <div
              className="h-4 w-0.5"
              style={{ borderRadius: "var(--radius-full)", backgroundColor: "var(--color-ink)" }}
            />
            <p className="label-caps">{title}</p>
          </div>
          {subtitle ? (
            <p
              className="truncate text-[11.5px]"
              style={{ color: "var(--color-ink-muted)" }}
            >
              {subtitle}
            </p>
          ) : null}
        </div>
        {action}
      </div>
      <div className={cn("order-section-body flex-1 overflow-auto", bodyClassName)}>{children}</div>
    </section>
  );
}

type OrderDialogFooterProps = {
  children: ReactNode;
  className?: string;
};

export function OrderDialogFooter({ children, className }: OrderDialogFooterProps) {
  return (
    <div className={cn("order-dialog-footer relative z-10 shrink-0 px-6 py-4", className)}>
      {children}
    </div>
  );
}

type OrderDialogSummaryProps = {
  children: ReactNode;
  className?: string;
};

export function OrderDialogSummary({ children, className }: OrderDialogSummaryProps) {
  return (
    <div className={cn("order-dialog-summary px-4 py-3 text-[12.5px]", className)}>
      {children}
    </div>
  );
}

type OrderDialogFieldProps = {
  label: ReactNode;
  children: ReactNode;
  className?: string;
};

export function OrderDialogField({ label, children, className }: OrderDialogFieldProps) {
  return (
    <label className={cn("order-form-field flex flex-col gap-1.5", className)}>
      <span className="label-caps">{label}</span>
      {children}
    </label>
  );
}
