"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Building2,
  ChevronRight,
  Settings,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/shared/auth";
import { useNavigationItems } from "@/shared/layout/hooks/useNavigation";
import {
  canAccessNavKey,
  canAccessPath,
} from "@/shared/auth/permissions";
import {
  DEFAULT_NAV_KEYS,
  NAV_GROUP_BY_KEY,
  NAV_ITEM_MAP,
} from "@/shared/layout/navigationConfig";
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
 * Layered light sidebar.
 * The app shell now uses a Codex-like low-contrast side panel while auth pages
 * can keep the darker editorial rail tokens.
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
  const { data: navigationItems } = useNavigationItems();
  const sidebarRef = useRef<HTMLElement | null>(null);
  const [openGroupKeys, setOpenGroupKeys] = useState<string[]>([]);
  const [flyout, setFlyout] = useState<SidebarFlyoutState | null>(null);

  const orderedKeys: string[] = ensureRequiredNavKeys(
    navigationItems?.map((item) => item.key) ?? [...DEFAULT_NAV_KEYS]
  );
  const normalizedOrderedKeys = orderedKeys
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
    return pathname === href || pathname.startsWith(`${href}/`);
  }

  function getGroupActive(group: (typeof navItems)[number]) {
    if (!("children" in group)) return false;
    return group.children.some((item) => isPathActive(item.href));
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
    "bg-[var(--color-sidebar-active)] text-[var(--color-sidebar-ink)]";
  const activeIconClass = "text-[var(--color-sidebar-ink-muted)]";
  const inactiveIconClass =
    "text-[var(--color-sidebar-ink-subtle)] group-hover:text-[var(--color-sidebar-ink-muted)]";
  const childRowClass =
    "group relative flex min-h-8 items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] font-medium transition-colors duration-[var(--duration-fast)]";
  const settingsActive = isPathActive("/settings");
  const platformActive = isPathActive("/platform");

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
                      groupActive || flyoutOpen ? activeRowClass : inactiveRowClass
                    )}
                    aria-haspopup="menu"
                    aria-expanded={flyoutOpen}
                    aria-label={collapsed ? item.label : undefined}
                    title={collapsed ? item.label : undefined}
                  >
                    <Icon
                      size={16}
                      className={groupActive || flyoutOpen ? activeIconClass : inactiveIconClass}
                    />
                    {collapsed ? null : (
                      <>
                        <span className="min-w-0 flex-1 truncate text-left">{item.label}</span>
                        <ChevronRight
                          size={14}
                          className={cn(
                            "text-[var(--color-sidebar-ink-subtle)] transition-transform duration-[var(--duration-fast)]",
                            flyoutOpen ? "translate-x-0.5 text-[var(--color-sidebar-ink-muted)]" : ""
                          )}
                        />
                      </>
                    )}
                  </button>
                </div>
              );
            }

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
                      const childActive = isPathActive(href);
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
          isPathActive={isPathActive}
          onNavigate={() => {
            setFlyout(null);
            onNavigate?.();
          }}
        />
      ) : null}

      <div className="space-y-1 px-3 pb-3 pt-1">
        {user?.is_platform_admin ? (
          <Link
            href="/platform/companies"
            onClick={onNavigate}
            className={cn(
              collapsed && !mobile ? collapsedNavRowClass : navRowClass,
              platformActive ? activeRowClass : inactiveRowClass
            )}
            aria-label="打开平台后台"
            title={collapsed && !mobile ? "平台后台" : undefined}
          >
            <Building2
              size={16}
              className={platformActive ? activeIconClass : inactiveIconClass}
            />
            {collapsed && !mobile ? null : (
              <span className="min-w-0 flex-1 truncate text-left">平台后台</span>
            )}
          </Link>
        ) : null}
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

function ensureRequiredNavKeys(keys: string[]): string[] {
  if (keys.includes("assistant")) return keys;
  const dashboardIndex = keys.indexOf("dashboard");
  if (dashboardIndex < 0) {
    return ["assistant", ...keys];
  }
  return [
    "assistant",
    ...keys.slice(0, dashboardIndex + 1),
    ...keys.slice(dashboardIndex + 1),
  ];
}

function ensureDashboardNavKey(keys: string[]): string[] {
  if (keys.includes("dashboard")) return keys;
  const assistantIndex = keys.indexOf("assistant");
  if (assistantIndex < 0) {
    return ["dashboard", ...keys];
  }
  return [
    ...keys.slice(0, assistantIndex + 1),
    "dashboard",
    ...keys.slice(assistantIndex + 1),
  ];
}

function SidebarFlyoutMenu({
  group,
  top,
  isPathActive,
  onNavigate,
}: {
  group: SidebarGroupItem;
  top: number;
  isPathActive: (href: string) => boolean;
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
            const active = isPathActive(href);
            return (
              <Link
                key={href}
                href={href}
                onClick={onNavigate}
                role="menuitem"
                className={cn(
                  "group flex min-h-8 items-center gap-2 rounded-md px-2.5 py-[7px] text-[13px] font-medium transition-colors duration-[var(--duration-fast)]",
                  active
                    ? "bg-[var(--color-sidebar-active)] text-[var(--color-ink)]"
                    : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                )}
              >
                <ChildIcon
                  size={14}
                  className={cn(
                    "shrink-0 transition-colors duration-[var(--duration-fast)]",
                    active
                      ? "text-[var(--color-ink-muted)]"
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
