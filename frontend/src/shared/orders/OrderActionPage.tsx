"use client";

import { Plus } from "lucide-react";
import type { ReactNode } from "react";

export function OrderActionPage({
  title,
  actionLabel,
  onAction,
  children,
}: {
  title: string;
  actionLabel: string;
  onAction: () => void;
  children: ReactNode;
}) {
  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <h1 className="text-4xl tracking-tight">{title}</h1>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="flex items-center justify-end">
          <button onClick={onAction} className="btn-ink">
            <Plus size={14} />
            {actionLabel}
          </button>
        </div>
      </div>

      {children}
    </div>
  );
}
