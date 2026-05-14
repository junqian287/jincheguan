"use client";

import type { ReactNode } from "react";

export function OrderFormPage({ children }: { children: ReactNode }) {
  return (
    <div
      className="order-workspace flex min-h-0 flex-1 flex-col"
      style={{ backgroundColor: "var(--color-canvas)" }}
    >
      {children}
    </div>
  );
}
