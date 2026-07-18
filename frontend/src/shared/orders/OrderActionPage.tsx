"use client";

import { Plus } from "lucide-react";
import type { ReactNode } from "react";

export function OrderActionPage({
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
      <div className="flex-1 overflow-auto px-6 py-5 sm:px-10 sm:py-6 lg:px-14">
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
