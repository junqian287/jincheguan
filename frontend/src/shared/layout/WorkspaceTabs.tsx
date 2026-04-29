"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { X } from "lucide-react";
import { cn } from "@/shared/lib/utils";
import {
  getPathFromTabHref,
  getWorkspaceTabInfo,
  normalizeTabHref,
} from "@/shared/layout/tabRegistry";

const STORAGE_KEY = "comebike.workspaceTabs.v1";
const MAX_TABS = 12;
const DASHBOARD_HREF = "/dashboard";

interface WorkspaceTab {
  href: string;
  label: string;
  pinned?: boolean;
  lastActiveAt: number;
}

function getCurrentHref(pathname: string, searchParams: { toString: () => string }) {
  const query = searchParams.toString();
  return query ? `${pathname}?${query}` : pathname;
}

function createTab(href: string, now = Date.now()): WorkspaceTab | null {
  const normalizedHref = normalizeTabHref(href);
  const info = getWorkspaceTabInfo(getPathFromTabHref(normalizedHref));
  if (!info) return null;
  return {
    href: normalizedHref,
    label: info.label,
    pinned: info.pinned,
    lastActiveAt: now,
  };
}

function readStoredTabs() {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as WorkspaceTab[];
    return parsed
      .filter((tab) => typeof tab.href === "string")
      .map((tab) => createTab(tab.href, tab.lastActiveAt))
      .filter((tab): tab is WorkspaceTab => Boolean(tab));
  } catch {
    return [];
  }
}

function ensureDashboardTab(tabs: WorkspaceTab[]) {
  if (tabs.some((tab) => tab.href === DASHBOARD_HREF)) return tabs;
  const dashboardTab = createTab(DASHBOARD_HREF, 0);
  return dashboardTab ? [dashboardTab, ...tabs] : tabs;
}

function mergeTabs(tabs: WorkspaceTab[]) {
  const merged = new Map<string, WorkspaceTab>();

  tabs.forEach((tab) => {
    const current = merged.get(tab.href);
    if (!current || tab.lastActiveAt >= current.lastActiveAt) {
      merged.set(tab.href, {
        ...current,
        ...tab,
        pinned: current?.pinned || tab.pinned,
      });
    }
  });

  return [...merged.values()];
}

function createInitialTabs(activeHref: string) {
  const activeTab = createTab(activeHref);
  return ensureDashboardTab(activeTab ? [activeTab] : []);
}

function trimTabs(tabs: WorkspaceTab[], activeHref: string) {
  if (tabs.length <= MAX_TABS) return tabs;

  const removable = [...tabs]
    .filter((tab) => !tab.pinned && tab.href !== activeHref)
    .sort((a, b) => a.lastActiveAt - b.lastActiveAt);
  const removeCount = tabs.length - MAX_TABS;
  const hrefsToRemove = new Set(removable.slice(0, removeCount).map((tab) => tab.href));

  return tabs.filter((tab) => !hrefsToRemove.has(tab.href));
}

export function WorkspaceTabs() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const router = useRouter();
  const activeHref = getCurrentHref(pathname, searchParams);
  const initialActiveHrefRef = useRef(activeHref);
  const [tabs, setTabs] = useState<WorkspaceTab[]>(() => createInitialTabs(initialActiveHrefRef.current));
  const [storageReady, setStorageReady] = useState(false);

  useEffect(() => {
    const initialHref = initialActiveHrefRef.current;
    const activeTab = createTab(initialHref);
    const restoredTabs = mergeTabs([...readStoredTabs(), ...(activeTab ? [activeTab] : [])]);

    setTabs(trimTabs(ensureDashboardTab(restoredTabs), initialHref));
    setStorageReady(true);
  }, []);

  useEffect(() => {
    const nextTab = createTab(activeHref);
    if (!nextTab) return;

    setTabs((current) => {
      const merged = current.some((tab) => tab.href === nextTab.href)
        ? current.map((tab) =>
            tab.href === nextTab.href
              ? { ...tab, label: nextTab.label, pinned: nextTab.pinned, lastActiveAt: Date.now() }
              : tab
          )
        : [...current, nextTab];

      return trimTabs(ensureDashboardTab(merged), nextTab.href);
    });
  }, [activeHref]);

  useEffect(() => {
    if (!storageReady) return;

    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(tabs));
    } catch {
      // Storage is a convenience; navigation must keep working if it is unavailable.
    }
  }, [storageReady, tabs]);

  const visibleTabs = useMemo(() => {
    return [...tabs].sort((a, b) => {
      if (a.pinned && !b.pinned) return -1;
      if (!a.pinned && b.pinned) return 1;
      return 0;
    });
  }, [tabs]);

  function closeTab(href: string) {
    const closingActive = href === activeHref;
    const nextTabs = tabs.filter((tab) => tab.href !== href);
    const safeTabs = ensureDashboardTab(nextTabs);
    setTabs(safeTabs);

    if (!closingActive) return;

    const orderedByRecent = [...safeTabs].sort((a, b) => b.lastActiveAt - a.lastActiveAt);
    const nextHref = orderedByRecent[0]?.href ?? DASHBOARD_HREF;
    router.push(nextHref);
  }

  if (visibleTabs.length === 0) return null;

  return (
    <div className="sticky top-0 z-20 border-b border-[color:var(--color-hairline)] bg-[var(--color-canvas)]/92 backdrop-blur-md">
      <nav aria-label="工作台标签页" className="flex min-h-10 items-end gap-1 overflow-x-auto px-3 pt-1">
        {visibleTabs.map((tab) => {
          const info = getWorkspaceTabInfo(getPathFromTabHref(tab.href));
          const Icon = info?.icon;
          const active = tab.href === activeHref;

          return (
            <div
              key={tab.href}
              className={cn(
                "group inline-flex h-8 max-w-[180px] shrink-0 items-center gap-1.5 rounded-t-[7px] px-2.5 text-[12.5px] font-medium transition-colors duration-[var(--duration-fast)]",
                active
                  ? "bg-[var(--color-surface)] text-[var(--color-ink)]"
                  : "text-[var(--color-ink-muted)] hover:bg-[var(--color-sidebar-hover)] hover:text-[var(--color-ink)]"
              )}
            >
              <Link
                href={tab.href}
                aria-current={active ? "page" : undefined}
                title={tab.label}
                className="flex min-w-0 flex-1 items-center gap-1.5"
              >
                {Icon ? (
                  <Icon
                    size={13}
                    className={active ? "text-[var(--color-ink-muted)]" : "text-[var(--color-ink-subtle)]"}
                  />
                ) : null}
                <span className="truncate">{tab.label}</span>
              </Link>
              {!tab.pinned ? (
                <button
                  type="button"
                  aria-label={`关闭 ${tab.label}`}
                  onClick={(event) => {
                    event.preventDefault();
                    event.stopPropagation();
                    closeTab(tab.href);
                  }}
                  className={cn(
                    "ml-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] text-[var(--color-ink-subtle)] transition-colors duration-[var(--duration-fast)] hover:bg-[color:hsl(220_10%_80%_/_0.45)] hover:text-[var(--color-ink)]",
                    active ? "opacity-100" : "opacity-70 group-hover:opacity-100"
                  )}
                >
                  <X size={11} />
                </button>
              ) : null}
            </div>
          );
        })}
      </nav>
    </div>
  );
}
