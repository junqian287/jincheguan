"use client";

import type { ReactNode } from "react";

export function OrderFormPage({ children }: { children: ReactNode }) {
  return (
    <div className="flex h-full min-h-0 flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {children}
    </div>
  );
}
