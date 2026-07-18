"use client";

import { X } from "lucide-react";
import Link from "next/link";
import type { PageTab } from "@/shared/layout/workspaceTabs";
import { cn } from "@/shared/lib/utils";

export function PageTabs({
  tabs,
  activeKey,
  onClose,
}: {
  tabs: PageTab[];
  activeKey: string;
  onClose: (key: string) => void;
}) {
  return (
    <nav
      aria-label="已打开页面"
      className="z-20 flex h-11 shrink-0 items-center border-b border-[var(--color-hairline)] bg-[var(--color-surface)]"
    >
      <div className="flex h-full min-w-0 flex-1 items-end gap-1 overflow-x-auto overflow-y-hidden px-2 pt-1">
        {tabs.map((tab) => {
          const active = tab.key === activeKey;
          return (
            <div
              key={tab.key}
              className={cn(
                "group mb-[-1px] flex h-10 max-w-[220px] shrink-0 items-center rounded-t-md border px-1 transition-colors duration-[var(--duration-fast)]",
                active
                  ? "border-[var(--color-hairline)] border-b-[var(--color-canvas)] bg-[var(--color-canvas)] text-[var(--color-ink)]"
                  : "border-transparent bg-transparent text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
              )}
            >
              <Link
                href={tab.href}
                title={tab.title}
                aria-current={active ? "page" : undefined}
                className="min-w-0 flex-1 truncate px-2 text-left text-[13px] font-medium"
              >
                {tab.title}
              </Link>
              {tab.pinned ? null : (
                <button
                  type="button"
                  onClick={() => onClose(tab.key)}
                  aria-label={`关闭${tab.title}`}
                  title="关闭"
                  className={cn(
                    "ml-1 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md transition-colors duration-[var(--duration-fast)]",
                    active
                      ? "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                      : "text-[var(--color-ink-subtle)] hover:bg-white hover:text-[var(--color-ink)]"
                  )}
                >
                  <X size={13} />
                </button>
              )}
            </div>
          );
        })}
      </div>
    </nav>
  );
}
