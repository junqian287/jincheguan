"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronRight, X } from "lucide-react";
import { useAuth } from "@/shared/auth";
import { useNavigationItems } from "@/shared/layout/hooks/useNavigation";
import { canAccessNavKey, canAccessPath } from "@/shared/auth/permissions";
import {
  DEFAULT_NAV_KEYS,
  NAV_GROUP_BY_KEY,
  NAV_ITEM_MAP,
} from "@/shared/layout/navigationConfig";
import { cn } from "@/shared/lib/utils";

/**
 * Layered light sidebar.
 * The app shell now uses a Codex-like low-contrast side panel while auth pages
 * can keep the darker editorial rail tokens.
 */
export function Sidebar({
  mobile = false,
  onNavigate,
  onClose,
}: {
  mobile?: boolean;
  onNavigate?: () => void;
  onClose?: () => void;
}) {
  const pathname = usePathname();
  const { user } = useAuth();
  const { data: navigationItems } = useNavigationItems();
  const orderedKeys = navigationItems?.map((item) => item.key) ?? DEFAULT_NAV_KEYS;
  const visibleKeys = ["dashboard", ...orderedKeys.filter((key) => key !== "dashboard")]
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
    .filter((item): item is NonNullable<typeof item> => item !== null);
  const [openGroupKeys, setOpenGroupKeys] = useState<string[]>([]);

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

  useEffect(() => {
    setOpenGroupKeys((current) => {
      if (activeGroupKey) {
        return current.includes(activeGroupKey) ? current : [...current, activeGroupKey];
      }
      if (current.length === 0 && firstGroupKey) {
        return [firstGroupKey];
      }
      return current;
    });
  }, [activeGroupKey, firstGroupKey]);

  function toggleGroup(key: string) {
    setOpenGroupKeys((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key]
    );
  }

  const navRowClass =
    "group relative flex min-h-8 w-full items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] font-medium transition-colors duration-[var(--duration-fast)]";
  const inactiveRowClass =
    "text-[var(--color-sidebar-ink-muted)] hover:bg-[var(--color-sidebar-hover)] hover:text-[var(--color-sidebar-ink)]";
  const activeRowClass =
    "bg-[var(--color-sidebar-active)] text-[var(--color-sidebar-ink)]";
  const activeIconClass = "text-[var(--color-sidebar-ink-muted)]";
  const inactiveIconClass =
    "text-[var(--color-sidebar-ink-subtle)] group-hover:text-[var(--color-sidebar-ink-muted)]";
  const childRowClass =
    "group relative flex min-h-8 items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] font-medium transition-colors duration-[var(--duration-fast)]";

  return (
    <aside
      className={cn(
        "relative z-20 flex h-full flex-col bg-[var(--color-sidebar)] text-[var(--color-sidebar-ink)]",
        mobile
          ? "w-[280px] max-w-[88vw] shadow-[0_24px_48px_-18px_rgba(12,13,16,0.24)]"
          : "w-[252px] overflow-hidden"
      )}
    >
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 right-0 w-px bg-[var(--color-sidebar-hairline)]"
      />

      {/* Logo */}
      <div className="relative flex h-[60px] items-center justify-between px-4">
        <Link
          href="/dashboard"
          className="group flex min-w-0 items-center gap-2.5 rounded-md px-2 py-1.5 transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-sidebar-hover)]"
        >
          <span
            aria-hidden
            className="relative inline-flex h-7 w-7 items-center justify-center rounded-[7px] bg-[var(--color-sidebar-active)] text-[11px] font-semibold text-[var(--color-accent)] shadow-[inset_0_0_0_1px_var(--color-sidebar-hairline),0_1px_1px_rgba(12,13,16,0.04)] transition-transform duration-[var(--duration-fast)] group-hover:scale-[1.03]"
          >
            <span className="tracking-tight">C</span>
          </span>
          <div className="min-w-0 flex flex-col leading-none">
            <span className="truncate font-display text-[17px] text-[var(--color-sidebar-ink)]">
              ComeBike
            </span>
          </div>
        </Link>
        {mobile ? (
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭导航菜单"
            className="rounded-md p-1.5 text-[var(--color-sidebar-ink-subtle)] transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-sidebar-hover)] hover:text-[var(--color-sidebar-ink)]"
          >
            <X size={16} />
          </button>
        ) : null}
      </div>

      {/* Nav */}
      <nav className="flex-1 space-y-1 overflow-y-auto px-3 pb-4 pt-1">
        <div className="label-caps-sidebar mb-2 px-2.5 pt-2">模块</div>
        {navItems.map((item) => {
          if ("children" in item) {
            const Icon = item.icon;
            const expanded = openGroupKeys.includes(item.key);

            return (
              <div key={item.key} className="space-y-px">
                <button
                  type="button"
                  onClick={() => toggleGroup(item.key)}
                  className={cn(navRowClass, inactiveRowClass)}
                >
                  <Icon
                    size={16}
                    className={inactiveIconClass}
                  />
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
              className={cn(navRowClass, active ? activeRowClass : inactiveRowClass)}
            >
              <Icon
                size={16}
                className={active ? activeIconClass : inactiveIconClass}
              />
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* User card */}
      <div className="border-t border-[color:var(--color-sidebar-hairline)] px-3 py-3">
        <Link
          href="/profile"
          className="group flex items-center gap-2.5 rounded-md px-2 py-2 transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-sidebar-hover)]"
        >
          <div className="relative flex h-8 w-8 flex-shrink-0 items-center justify-center overflow-hidden rounded-full bg-[var(--color-sidebar-active)] text-[12px] font-medium text-[var(--color-sidebar-ink)] shadow-[inset_0_0_0_1px_var(--color-sidebar-hairline)]">
            <span>{(user?.real_name ?? "用").slice(0, 1)}</span>
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[12.5px] font-medium text-[var(--color-sidebar-ink)]">
              {user?.real_name ?? "未登录"}
            </div>
            <div className="mt-[2px] flex items-center gap-1.5 truncate text-[11px] text-[var(--color-sidebar-ink-subtle)]">
              <span className="dot-pulse text-[color:hsl(155_45%_42%)]" style={{ width: 6, height: 6 }} />
              <span className="truncate">
                {user?.company_name ? `${user.company_name} · ${user.role}` : user?.role ?? ""}
              </span>
            </div>
          </div>
          <ChevronRight
            size={13}
            className="text-[var(--color-sidebar-ink-subtle)] opacity-0 transition-opacity duration-[var(--duration-fast)] group-hover:opacity-100"
          />
        </Link>
      </div>
    </aside>
  );
}
