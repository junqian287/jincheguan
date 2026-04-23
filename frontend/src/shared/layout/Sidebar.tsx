"use client";

import { useEffect, useRef, useState } from "react";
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
 * Dark-rail sidebar.
 * Design lang: Linear + Vercel. See frontend/DESIGN.md §4 (Sidebar).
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
  const triggerRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const closeTimerRef = useRef<number | null>(null);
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
  const [openGroupKey, setOpenGroupKey] = useState<string | null>(null);
  const [popupTop, setPopupTop] = useState(0);
  const [popupConnectorTop, setPopupConnectorTop] = useState(0);

  function getGroupActive(group: (typeof navItems)[number]) {
    if (!("children" in group)) return false;
    return group.children.some((item) => pathname === item.href || pathname.startsWith(`${item.href}/`));
  }

  function updatePopupTop(groupKey: string) {
    const trigger = triggerRefs.current[groupKey];
    if (!trigger) return;
    const nextPopupTop = Math.max(trigger.offsetTop - 6, 12);
    setPopupTop(nextPopupTop);
    setPopupConnectorTop(
      Math.max(trigger.offsetTop + trigger.offsetHeight / 2 - nextPopupTop - 14, 14)
    );
  }

  function clearCloseTimer() {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  }

  function openGroupPopup(groupKey: string) {
    clearCloseTimer();
    updatePopupTop(groupKey);
    setOpenGroupKey(groupKey);
  }

  function closeGroupPopupImmediately() {
    clearCloseTimer();
    setOpenGroupKey(null);
  }

  function scheduleCloseGroupPopup() {
    clearCloseTimer();
    closeTimerRef.current = window.setTimeout(() => {
      setOpenGroupKey(null);
      closeTimerRef.current = null;
    }, 140);
  }

  function scheduleCloseGroupPopupFast() {
    clearCloseTimer();
    closeTimerRef.current = window.setTimeout(() => {
      setOpenGroupKey(null);
      closeTimerRef.current = null;
    }, 50);
  }

  useEffect(() => {
    if (openGroupKey) updatePopupTop(openGroupKey);
  }, [openGroupKey]);

  useEffect(() => {
    if (!mobile) return;
    const activeGroup = navItems.find(
      (item) =>
        "children" in item &&
        item.children.some((child) => pathname === child.href || pathname.startsWith(`${child.href}/`))
    );
    setOpenGroupKey(activeGroup && "children" in activeGroup ? activeGroup.key : null);
  }, [mobile, navItems, pathname]);

  useEffect(() => {
    const handleResize = () => {
      if (openGroupKey) updatePopupTop(openGroupKey);
    };
    window.addEventListener("resize", handleResize);
    return () => {
      window.removeEventListener("resize", handleResize);
      clearCloseTimer();
    };
  }, [openGroupKey]);

  const openGroup = navItems.find((item) => "children" in item && item.key === openGroupKey);

  return (
    <aside
      className={cn(
        "relative z-20 flex h-full flex-col",
        "bg-[var(--color-rail)] text-[var(--color-rail-ink)]",
        mobile
          ? "w-[260px] max-w-[85vw] shadow-[0_24px_48px_-18px_rgba(12,13,16,0.45)]"
          : "w-[240px] overflow-visible"
      )}
    >
      {/* Subtle right-edge hairline against canvas */}
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 right-0 w-px bg-[color:hsl(220_10%_16%)]"
      />

      {/* Logo */}
      <div className="relative flex h-[60px] items-center justify-between px-5">
        <Link href="/dashboard" className="group flex items-center gap-2.5">
          <span
            aria-hidden
            className="relative inline-flex h-7 w-7 items-center justify-center rounded-[7px] bg-[var(--color-accent)] text-[11px] font-semibold text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.2),0_4px_12px_-4px_rgba(201,100,66,0.5)] transition-transform duration-[var(--duration-fast)] group-hover:scale-[1.03]"
          >
            <span className="tracking-tight">C</span>
          </span>
          <div className="flex flex-col leading-none">
            <span className="font-display text-[17px] text-[var(--color-rail-ink)]">
              ComeBike
            </span>
            <span className="label-caps-rail mt-[3px]">Operations</span>
          </div>
        </Link>
        {mobile ? (
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭导航菜单"
            className="rounded-md p-1.5 text-[var(--color-rail-ink-muted)] transition hover:bg-white/5 hover:text-[var(--color-rail-ink)]"
          >
            <X size={16} />
          </button>
        ) : null}
      </div>

      {/* Nav */}
      <nav className="flex-1 space-y-px overflow-y-auto px-3 pb-4 pt-1">
        <div className="label-caps-rail mb-2 px-2.5 pt-2">Navigation</div>
        {navItems.map((item) => {
          if ("children" in item) {
            const Icon = item.icon;
            const active = getGroupActive(item);
            const expanded = openGroupKey === item.key;

            if (mobile) {
              return (
                <div key={item.key}>
                  <button
                    type="button"
                    onClick={() => setOpenGroupKey((prev) => (prev === item.key ? null : item.key))}
                    className={cn(
                      "group relative flex w-full items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] transition-colors duration-[var(--duration-fast)]",
                      active
                        ? "bg-white/[0.06] text-white"
                        : "text-[var(--color-rail-ink-muted)] hover:bg-white/[0.04] hover:text-[var(--color-rail-ink)]"
                    )}
                  >
                    {active ? (
                      <span
                        aria-hidden
                        className="absolute left-0 top-1/2 h-4 w-[2px] -translate-y-1/2 rounded-r-full bg-[var(--color-accent)]"
                      />
                    ) : null}
                    <Icon size={16} className={cn(active ? "text-white" : "text-[var(--color-rail-ink-subtle)] group-hover:text-[var(--color-rail-ink-muted)]")} />
                    <span className="flex-1 text-left">{item.label}</span>
                    <ChevronRight
                      size={14}
                      className={cn(
                        "text-[var(--color-rail-ink-subtle)] transition-transform duration-[var(--duration-fast)]",
                        expanded ? "rotate-90" : ""
                      )}
                    />
                  </button>
                  {expanded ? (
                    <div className="ml-7 mt-px space-y-px border-l border-[color:hsl(220_10%_16%)] pl-2">
                      {item.children.map(({ href, label, icon: ChildIcon }) => {
                        const childActive = pathname === href || pathname.startsWith(`${href}/`);
                        return (
                          <Link
                            key={href}
                            href={href}
                            onClick={onNavigate}
                            className={cn(
                              "flex items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] transition-colors duration-[var(--duration-fast)]",
                              childActive
                                ? "bg-white/[0.06] text-white"
                                : "text-[var(--color-rail-ink-muted)] hover:bg-white/[0.04] hover:text-[var(--color-rail-ink)]"
                            )}
                          >
                            <ChildIcon size={14} />
                            <span className="min-w-0 flex-1">{label}</span>
                          </Link>
                        );
                      })}
                    </div>
                  ) : null}
                </div>
              );
            }

            return (
              <button
                key={item.key}
                ref={(node) => {
                  triggerRefs.current[item.key] = node;
                }}
                type="button"
                onMouseEnter={() => openGroupPopup(item.key)}
                onMouseLeave={scheduleCloseGroupPopup}
                onFocus={() => openGroupPopup(item.key)}
                className={cn(
                  "group relative flex w-full items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] transition-colors duration-[var(--duration-fast)]",
                  active
                    ? "bg-white/[0.06] text-white"
                    : "text-[var(--color-rail-ink-muted)] hover:bg-white/[0.04] hover:text-[var(--color-rail-ink)]"
                )}
              >
                {active ? (
                  <span
                    aria-hidden
                    className="absolute left-0 top-1/2 h-4 w-[2px] -translate-y-1/2 rounded-r-full bg-[var(--color-accent)]"
                  />
                ) : null}
                <Icon size={16} className={cn(active ? "text-white" : "text-[var(--color-rail-ink-subtle)] group-hover:text-[var(--color-rail-ink-muted)]")} />
                <span className="flex-1 text-left">{item.label}</span>
                <ChevronRight
                  size={13}
                  className={cn(
                    "text-[var(--color-rail-ink-subtle)] opacity-0 transition-opacity duration-[var(--duration-fast)] group-hover:opacity-100",
                    active ? "opacity-80" : ""
                  )}
                />
              </button>
            );
          }

          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              onMouseEnter={closeGroupPopupImmediately}
              className={cn(
                "group relative flex items-center gap-2.5 rounded-md px-2.5 py-[7px] text-[13px] transition-colors duration-[var(--duration-fast)]",
                active
                  ? "bg-white/[0.06] text-white"
                  : "text-[var(--color-rail-ink-muted)] hover:bg-white/[0.04] hover:text-[var(--color-rail-ink)]"
              )}
            >
              {active ? (
                <span
                  aria-hidden
                  className="absolute left-0 top-1/2 h-4 w-[2px] -translate-y-1/2 rounded-r-full bg-[var(--color-accent)]"
                />
              ) : null}
              <Icon size={16} className={cn(active ? "text-white" : "text-[var(--color-rail-ink-subtle)] group-hover:text-[var(--color-rail-ink-muted)]")} />
              {item.label}
            </Link>
          );
        })}
      </nav>

      {/* Desktop group popup */}
      {!mobile && openGroup && "children" in openGroup ? (
        <div
          onMouseEnter={() => openGroupPopup(openGroup.key)}
          onMouseLeave={scheduleCloseGroupPopupFast}
          className="absolute left-full z-30"
          style={{ top: popupTop }}
        >
          <div
            className="animate-slide-in relative ml-2 w-[260px] p-1.5"
            style={{
              borderRadius: "var(--radius-lg)",
              backgroundColor: "var(--color-canvas)",
              border: "1px solid var(--color-hairline)",
              boxShadow:
                "0 1px 2px rgba(12, 13, 16, 0.04), 0 12px 28px -14px rgba(12, 13, 16, 0.18)",
            }}
          >
            <div
              className="absolute left-[-5px] h-[9px] w-[9px] rotate-45"
              style={{
                top: popupConnectorTop,
                backgroundColor: "var(--color-canvas)",
                borderBottom: "1px solid var(--color-hairline)",
                borderLeft: "1px solid var(--color-hairline)",
              }}
            />
            <div className="label-caps px-2 pb-1.5 pt-1">{openGroup.label}</div>
            <div className="space-y-px">
              {openGroup.children.map(({ href, label, icon: Icon }) => {
                const active = pathname === href || pathname.startsWith(`${href}/`);
                return (
                  <Link
                    key={href}
                    href={href}
                    onClick={onNavigate}
                    className={cn(
                      "group flex items-center gap-2.5 rounded-md px-2 py-2 text-[13px] transition-colors duration-[var(--duration-fast)]",
                      active
                        ? "bg-[var(--color-accent-wash)] text-[var(--color-accent-pressed)]"
                        : "text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
                    )}
                  >
                    <Icon
                      size={14}
                      className={cn(
                        active ? "text-[var(--color-accent)]" : "text-[var(--color-ink-subtle)]"
                      )}
                    />
                    <span className="min-w-0 flex-1">{label}</span>
                    <ChevronRight
                      size={13}
                      className={cn(
                        "text-[var(--color-ink-subtle)] opacity-0 transition-opacity duration-[var(--duration-fast)] group-hover:opacity-100",
                        active ? "text-[var(--color-accent)] opacity-80" : ""
                      )}
                    />
                  </Link>
                );
              })}
            </div>
          </div>
        </div>
      ) : null}

      {/* User card */}
      <div className="border-t border-[color:hsl(220_10%_16%)] px-3 py-3">
        <Link
          href="/profile"
          className="group flex items-center gap-2.5 rounded-md px-2 py-2 transition-colors duration-[var(--duration-fast)] hover:bg-white/[0.04]"
        >
          <div className="relative flex h-8 w-8 flex-shrink-0 items-center justify-center overflow-hidden rounded-full bg-[var(--color-rail-elevated)] text-[12px] font-medium text-[var(--color-rail-ink)] ring-1 ring-inset ring-white/5">
            <span>{(user?.real_name ?? "用").slice(0, 1)}</span>
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[12.5px] font-medium text-[var(--color-rail-ink)]">
              {user?.real_name ?? "未登录"}
            </div>
            <div className="mt-[2px] flex items-center gap-1.5 truncate text-[11px] text-[var(--color-rail-ink-subtle)]">
              <span className="dot-pulse text-[color:hsl(155_45%_50%)]" style={{ width: 6, height: 6 }} />
              <span className="truncate">
                {user?.company_name ? `${user.company_name} · ${user.role}` : user?.role ?? ""}
              </span>
            </div>
          </div>
          <ChevronRight
            size={13}
            className="text-[var(--color-rail-ink-subtle)] opacity-0 transition-opacity duration-[var(--duration-fast)] group-hover:opacity-100"
          />
        </Link>
      </div>
    </aside>
  );
}
