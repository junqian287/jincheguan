"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChevronRight,
  Settings,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/shared/auth";
import {
  canAccessNavKey,
  canAccessPath,
} from "@/shared/auth/permissions";
import {
  DEFAULT_NAV_KEYS,
  NAV_GROUP_BY_KEY,
  NAV_ITEM_MAP,
} from "@/shared/layout/navigationConfig";
import {
  getActiveNavigationHref,
  isNavigationHrefActive,
} from "@/shared/layout/sidebarActivePath";
import { cn } from "@/shared/lib/utils";

interface SidebarChildItem {
  href: string;
  label: string;
  icon: LucideIcon;
}

interface SidebarGroupItem {
  key: string;
  label: string;
  icon: LucideIcon;
  children: readonly SidebarChildItem[];
}

interface SidebarFlyoutState {
  key: string;
  top: number;
}

/**
 * Standard blue application sidebar.
 * Auth pages keep the separate darker editorial rail tokens.
 */
export function Sidebar({
  mobile = false,
  collapsed = false,
  onNavigate,
  onClose,
}: {
  mobile?: boolean;
  collapsed?: boolean;
  onNavigate?: () => void;
  onClose?: () => void;
}) {
  const pathname = usePathname();
  const { user } = useAuth();
  const sidebarRef = useRef<HTMLElement | null>(null);
  const [openGroupKeys, setOpenGroupKeys] = useState<string[]>([]);
  const [flyout, setFlyout] = useState<SidebarFlyoutState | null>(null);

  const orderedKeys: string[] = [...DEFAULT_NAV_KEYS];
  const normalizedOrderedKeys = orderedKeys
    .filter((key) => key !== "assistant")
    .filter((key) => key !== "wholesale")
    .filter((key) => key !== "counterparties")
    .filter((key) => key !== "settings")
    .filter((key) => !(key === "accounts" && orderedKeys.includes("finance")))
    .filter((key) => !(key === "system-users" && orderedKeys.includes("settings")));
  const visibleKeys = ensureDashboardNavKey(normalizedOrderedKeys)
    .filter((key) => canAccessNavKey(user, key))
    .filter(Boolean);
  const navItems = visibleKeys
    .map((key) => {
      const groupedItem = NAV_GROUP_BY_KEY[key as keyof typeof NAV_GROUP_BY_KEY];
      if (groupedItem) {
        const children = groupedItem.children.filter((child) => canAccessPath(user, child.href));
        return children.length > 0 ? { ...groupedItem, children } : null;
      }
      return NAV_ITEM_MAP[key as keyof typeof NAV_ITEM_MAP];
    })
    .filter((item): item is NonNullable<typeof item> => item != null);

  function isPathActive(href: string) {
    return isNavigationHrefActive(pathname, href);
  }

  function getActiveChildHref(children: readonly SidebarChildItem[]) {
    return getActiveNavigationHref(pathname, children.map((item) => item.href));
  }

  function getGroupActive(group: (typeof navItems)[number]) {
    if (!("children" in group)) return false;
    return getActiveChildHref(group.children) != null;
  }

  const activeGroup = navItems.find((item) => "children" in item && getGroupActive(item));
  const activeGroupKey = activeGroup && "children" in activeGroup ? activeGroup.key : null;
  const firstGroup = navItems.find((item) => "children" in item);
  const firstGroupKey = firstGroup && "children" in firstGroup ? firstGroup.key : null;
  const activeFlyoutGroup = flyout
    ? navItems.find((item) => "children" in item && item.key === flyout.key)
    : null;

  useEffect(() => {
    if (!mobile) return;
    setOpenGroupKeys((current) => {
      if (activeGroupKey) {
        return current.includes(activeGroupKey) ? current : [...current, activeGroupKey];
      }
      if (current.length === 0 && firstGroupKey) {
        return [firstGroupKey];
      }
      return current;
    });
  }, [activeGroupKey, firstGroupKey, mobile]);

  useEffect(() => {
    setFlyout(null);
  }, [pathname]);

  function openFlyout(
    item: SidebarGroupItem,
    triggerElement: HTMLElement
  ) {
    if (mobile) return;
    const sidebarBox = sidebarRef.current?.getBoundingClientRect();
    const triggerBox = triggerElement.getBoundingClientRect();
    if (!sidebarBox) return;

    const estimatedPanelHeight = Math.min(420, 56 + item.children.length * 38);
    const maxTop = Math.max(12, window.innerHeight - sidebarBox.top - estimatedPanelHeight - 12);
    const nextTop = Math.max(12, Math.min(triggerBox.top - sidebarBox.top, maxTop));
    setFlyout({ key: item.key, top: nextTop });
  }

  function closeFlyout() {
    if (!mobile) setFlyout(null);
  }

  function toggleGroup(key: string) {
    setOpenGroupKeys((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key]
    );
  }

  const navRowClass =
    "group relative flex min-h-8 w-full items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] font-medium transition-colors duration-[var(--duration-fast)]";
  const collapsedNavRowClass =
    "group relative flex h-10 w-10 items-center justify-center rounded-md text-[13px] font-medium transition-colors duration-[var(--duration-fast)]";
  const inactiveRowClass =
    "text-[var(--color-sidebar-ink-muted)] hover:bg-[var(--color-sidebar-hover)] hover:text-[var(--color-sidebar-ink)]";
  const activeRowClass =
    "bg-[var(--color-sidebar-active)] text-[var(--color-sidebar-active-ink)] shadow-[0_1px_2px_hsl(217_85%_25%_/_0.18)]";
  const flyoutRowClass =
    "bg-[var(--color-sidebar-hover)] text-[var(--color-sidebar-ink)]";
  const activeIconClass = "text-[var(--color-sidebar-active-ink)]";
  const flyoutIconClass = "text-[var(--color-sidebar-ink-muted)]";
  const inactiveIconClass =
    "text-[var(--color-sidebar-ink-subtle)] group-hover:text-[var(--color-sidebar-ink-muted)]";
  const childRowClass =
    "group relative flex min-h-8 items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] font-medium transition-colors duration-[var(--duration-fast)]";
  const settingsActive = isPathActive("/settings");

  return (
    <aside
      ref={sidebarRef}
      onMouseLeave={closeFlyout}
      className={cn(
        "relative z-20 flex h-full flex-col bg-[var(--color-sidebar)] text-[var(--color-sidebar-ink)] transition-[width] duration-[var(--duration-medium)] ease-[var(--ease-premium)]",
        mobile
          ? "w-[280px] max-w-[88vw] shadow-[0_24px_48px_-18px_rgba(12,13,16,0.24)]"
          : collapsed
            ? "w-16 overflow-visible"
            : "w-[252px] overflow-visible"
      )}
    >
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 right-0 w-px bg-[var(--color-sidebar-hairline)]"
      />

      {mobile ? (
        <div className="relative flex min-h-14 items-center justify-between border-b border-[color:var(--color-sidebar-hairline)] px-4 py-3">
          <span className="text-[14px] font-medium text-[var(--color-sidebar-ink)]">导航菜单</span>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭导航菜单"
            className="rounded-md p-1.5 text-[var(--color-sidebar-ink-subtle)] transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-sidebar-hover)] hover:text-[var(--color-sidebar-ink)]"
          >
            <X size={16} />
          </button>
        </div>
      ) : null}

      {/* Nav */}
      <nav
        className={cn(
          "flex-1 space-y-1 overflow-y-auto pb-4",
          collapsed && !mobile ? "px-3 pt-3" : "px-3 pt-4"
        )}
        onScroll={closeFlyout}
      >
        {navItems.map((item) => {
          if ("children" in item) {
            const Icon = item.icon;
            const expanded = openGroupKeys.includes(item.key);
            const groupActive = getGroupActive(item);
            const flyoutOpen = flyout?.key === item.key;

            if (!mobile) {
              return (
                <div key={item.key}>
                  <button
                    type="button"
                    onPointerEnter={(event) => openFlyout(item, event.currentTarget)}
                    onMouseEnter={(event) => openFlyout(item, event.currentTarget)}
                    onFocus={(event) => openFlyout(item, event.currentTarget)}
                    onClick={(event) => openFlyout(item, event.currentTarget)}
                    className={cn(
                      collapsed ? collapsedNavRowClass : navRowClass,
                      groupActive
                        ? activeRowClass
                        : flyoutOpen
                          ? flyoutRowClass
                          : inactiveRowClass
                    )}
                    aria-haspopup="menu"
                    aria-expanded={flyoutOpen}
                    aria-label={collapsed ? item.label : undefined}
                    title={collapsed ? item.label : undefined}
                  >
                    <Icon
                      size={16}
                      className={
                        groupActive
                          ? activeIconClass
                          : flyoutOpen
                            ? flyoutIconClass
                            : inactiveIconClass
                      }
                    />
                    {collapsed ? null : (
                      <>
                        <span className="min-w-0 flex-1 truncate text-left">{item.label}</span>
                        <ChevronRight
                          size={14}
                          className={cn(
                            "text-[var(--color-sidebar-ink-subtle)] transition-transform duration-[var(--duration-fast)]",
                            flyoutOpen ? "translate-x-0.5" : "",
                            groupActive
                              ? "text-[var(--color-sidebar-active-ink)]"
                              : flyoutOpen
                                ? "text-[var(--color-sidebar-ink-muted)]"
                                : ""
                          )}
                        />
                      </>
                    )}
                  </button>
                </div>
              );
            }

            const activeChildHref = getActiveChildHref(item.children);
            return (
              <div key={item.key} className="space-y-px">
                <button
                  type="button"
                  onClick={() => toggleGroup(item.key)}
                  className={cn(navRowClass, inactiveRowClass)}
                >
                  <Icon size={16} className={inactiveIconClass} />
                  <span className="min-w-0 flex-1 truncate text-left">{item.label}</span>
                  <ChevronRight
                    size={14}
                    className={cn(
                      "text-[var(--color-sidebar-ink-subtle)] transition-transform duration-[var(--duration-fast)]",
                      expanded ? "rotate-90" : ""
                    )}
                  />
                </button>
                {expanded ? (
                  <div className="ml-[18px] mt-1 space-y-px border-l border-[color:var(--color-sidebar-hairline)] pl-2.5">
                    {item.children.map(({ href, label, icon: ChildIcon }) => {
                      const childActive = activeChildHref === href;
                      return (
                        <Link
                          key={href}
                          href={href}
                          onClick={onNavigate}
                          className={cn(
                            childRowClass,
                            childActive ? activeRowClass : inactiveRowClass
                          )}
                        >
                          <ChildIcon
                            size={14}
                            className={childActive ? activeIconClass : inactiveIconClass}
                          />
                          <span className="min-w-0 flex-1 truncate">{label}</span>
                        </Link>
                      );
                    })}
                  </div>
                ) : null}
              </div>
            );
          }

          const active = isPathActive(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              className={cn(
                collapsed && !mobile ? collapsedNavRowClass : navRowClass,
                active ? activeRowClass : inactiveRowClass
              )}
              aria-label={collapsed && !mobile ? item.label : undefined}
              title={collapsed && !mobile ? item.label : undefined}
            >
              <Icon size={16} className={active ? activeIconClass : inactiveIconClass} />
              {collapsed && !mobile ? null : <span className="min-w-0 flex-1 truncate">{item.label}</span>}
            </Link>
          );
        })}
      </nav>

      {!mobile && activeFlyoutGroup && "children" in activeFlyoutGroup ? (
        <SidebarFlyoutMenu
          group={activeFlyoutGroup}
          top={flyout?.top ?? 12}
          activeHref={getActiveChildHref(activeFlyoutGroup.children)}
          onNavigate={() => {
            setFlyout(null);
            onNavigate?.();
          }}
        />
      ) : null}

      <div className="space-y-1 px-3 pb-3 pt-1">
        <Link
          href="/settings"
          onClick={onNavigate}
          className={cn(
            collapsed && !mobile ? collapsedNavRowClass : navRowClass,
            settingsActive ? activeRowClass : inactiveRowClass
          )}
          aria-label="打开设置"
          title={collapsed && !mobile ? "设置" : undefined}
        >
          <Settings
            size={16}
            className={settingsActive ? activeIconClass : inactiveIconClass}
          />
          {collapsed && !mobile ? null : (
            <span className="min-w-0 flex-1 truncate text-left">设置</span>
          )}
        </Link>
      </div>
    </aside>
  );
}

function ensureDashboardNavKey(keys: string[]): string[] {
  if (keys.includes("dashboard")) return keys;
  return ["dashboard", ...keys];
}

function SidebarFlyoutMenu({
  group,
  top,
  activeHref,
  onNavigate,
}: {
  group: SidebarGroupItem;
  top: number;
  activeHref: string | null;
  onNavigate?: () => void;
}) {
  return (
    <div
      className="absolute left-[calc(100%-1px)] z-50 w-[218px] pl-2 animate-fade-in"
      style={{ top }}
    >
      <div className="rounded-md border border-[var(--color-hairline)] bg-[var(--color-surface)] p-2 text-[var(--color-ink)] shadow-[0_18px_42px_-24px_rgba(12,13,16,0.35),0_8px_20px_-16px_rgba(12,13,16,0.22)]">
        <div className="space-y-1">
          {group.children.map(({ href, label, icon: ChildIcon }) => {
            const active = activeHref === href;
            return (
              <Link
                key={href}
                href={href}
                onClick={onNavigate}
                role="menuitem"
                className={cn(
                  "group flex min-h-8 items-center gap-2 rounded-md px-2.5 py-[7px] text-[13px] font-medium transition-colors duration-[var(--duration-fast)]",
                  active
                    ? "bg-[var(--color-sidebar)] text-[var(--color-sidebar-active)]"
                    : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                )}
              >
                <ChildIcon
                  size={14}
                  className={cn(
                    "shrink-0 transition-colors duration-[var(--duration-fast)]",
                    active
                      ? "text-[var(--color-sidebar-active)]"
                      : "text-[var(--color-ink-subtle)] group-hover:text-[var(--color-ink-muted)]"
                  )}
                />
                <span className="min-w-0 flex-1 truncate">{label}</span>
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}
