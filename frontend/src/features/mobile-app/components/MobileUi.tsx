"use client";

import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/shared/lib/utils";

export function MaterialSymbol({
  name,
  size = 20,
  filled = false,
  className,
}: {
  name: string;
  size?: number;
  filled?: boolean;
  className?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={cn("material-symbols-rounded shrink-0 select-none", className)}
      style={{
        fontSize: size,
        fontVariationSettings: `'FILL' ${filled ? 1 : 0}, 'wght' 450, 'GRAD' 0, 'opsz' ${size}`,
      }}
    >
      {name}
    </span>
  );
}

export function MobilePageIntro({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <header className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        {eyebrow ? (
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#7a8394]">
            {eyebrow}
          </div>
        ) : null}
        <h1 className="font-sans text-[22px] font-semibold leading-tight tracking-[-0.025em] text-[#172033]">
          {title}
        </h1>
        {description ? (
          <p className="mt-1.5 text-[12px] leading-5 text-[#667085]">{description}</p>
        ) : null}
      </div>
      {action}
    </header>
  );
}

export function MobileSurface({
  children,
  className,
  as = "section",
}: {
  children: ReactNode;
  className?: string;
  as?: "section" | "article" | "div";
}) {
  const Component = as;
  return (
    <Component
      className={cn(
        "rounded-[16px] border border-[#e4e8ef] bg-white shadow-[0_1px_2px_rgba(16,24,40,0.025)]",
        className
      )}
    >
      {children}
    </Component>
  );
}

export function MobileSectionHeading({
  title,
  meta,
}: {
  title: string;
  meta?: ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <h2 className="font-sans text-[15px] font-semibold tracking-[-0.012em] text-[#1f2937]">
        {title}
      </h2>
      {meta ? <div className="text-[11px] text-[#7a8394]">{meta}</div> : null}
    </div>
  );
}

export function MobileStatusPill({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: "neutral" | "blue" | "green" | "amber" | "red";
  className?: string;
}) {
  const tones = {
    neutral: "bg-[#f2f4f7] text-[#5d6676]",
    blue: "bg-[#edf3ff] text-[#315b9a]",
    green: "bg-[#eaf7f0] text-[#277354]",
    amber: "bg-[#fff6e5] text-[#9a681f]",
    red: "bg-[#fff0ef] text-[#b54747]",
  } as const;
  return (
    <span
      className={cn(
        "inline-flex min-h-6 items-center rounded-full px-2.5 text-[11px] font-medium",
        tones[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function MobileButton({
  children,
  variant = "primary",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
}) {
  const variants = {
    primary:
      "border-[#244f8f] bg-[#244f8f] text-white shadow-[0_4px_10px_rgba(36,79,143,0.16)] hover:bg-[#1e447c]",
    secondary: "border-[#d9dee7] bg-white text-[#25324a] hover:bg-[#f7f9fc]",
    ghost: "border-transparent bg-transparent text-[#5c6678] hover:bg-[#f2f5f9]",
    danger: "border-[#f0c7c4] bg-[#fff5f4] text-[#b23a35] hover:bg-[#ffefed]",
  } as const;
  return (
    <button
      {...props}
      className={cn(
        "inline-flex min-h-11 items-center justify-center gap-2 rounded-[12px] border px-4 text-[14px] font-semibold transition disabled:cursor-not-allowed disabled:opacity-50",
        variants[variant],
        className
      )}
    >
      {children}
    </button>
  );
}

export function MobileState({
  icon,
  title,
  text,
  tone = "neutral",
  action,
}: {
  icon: string;
  title: string;
  text: string;
  tone?: "neutral" | "danger" | "warning";
  action?: ReactNode;
}) {
  const toneClass =
    tone === "danger"
      ? "bg-[#fff5f4] text-[#b54747]"
      : tone === "warning"
        ? "bg-[#fff8eb] text-[#a46b1f]"
        : "bg-[#eef3fb] text-[#315b9a]";
  return (
    <MobileSurface className="px-5 py-8 text-center">
      <div className={cn("mx-auto grid h-12 w-12 place-items-center rounded-full", toneClass)}>
        <MaterialSymbol name={icon} size={24} />
      </div>
      <h2 className="mt-4 font-sans text-[16px] font-semibold text-[#1f2937]">{title}</h2>
      <p className="mx-auto mt-1.5 max-w-[280px] text-[12px] leading-5 text-[#667085]">{text}</p>
      {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
    </MobileSurface>
  );
}

export function MobileSkeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "animate-pulse rounded-[12px] bg-[linear-gradient(90deg,#f1f3f6_25%,#f8f9fb_50%,#f1f3f6_75%)] bg-[length:200%_100%]",
        className
      )}
    />
  );
}
