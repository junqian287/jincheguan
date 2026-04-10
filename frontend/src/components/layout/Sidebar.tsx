"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronRight } from "lucide-react";
import { useAuth } from "@/components/layout/AuthProvider";
import { useNavigationItems } from "@/lib/hooks/useNavigation";
import {
  DEFAULT_NAV_KEYS,
  NAV_GROUP_BY_KEY,
  NAV_ITEM_MAP,
} from "@/components/layout/navigationConfig";
import { cn } from "@/lib/utils";

export function Sidebar() {
  const pathname = usePathname();
  const { user } = useAuth();
  const { data: navigationItems } = useNavigationItems();
  const triggerRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const closeTimerRef = useRef<number | null>(null);
  const orderedKeys = navigationItems?.map((item) => item.key) ?? DEFAULT_NAV_KEYS;
  const visibleKeys = orderedKeys
    .filter((key) => !(key === "accounts" && user?.role !== "超级管理员"))
    .filter(Boolean);
  const navItems = visibleKeys
    .map((key) => {
      const groupedItem = NAV_GROUP_BY_KEY[key as keyof typeof NAV_GROUP_BY_KEY];
      if (groupedItem) {
        return groupedItem;
      }
      return NAV_ITEM_MAP[key as keyof typeof NAV_ITEM_MAP];
    })
    .filter(Boolean);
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
    const nextPopupTop = Math.max(trigger.offsetTop - 10, 12);
    setPopupTop(nextPopupTop);
    setPopupConnectorTop(
      Math.max(trigger.offsetTop + trigger.offsetHeight / 2 - nextPopupTop - 18, 18)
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
    }, 120);
  }

  function scheduleCloseGroupPopupFast() {
    clearCloseTimer();
    closeTimerRef.current = window.setTimeout(() => {
      setOpenGroupKey(null);
      closeTimerRef.current = null;
    }, 40);
  }

  useEffect(() => {
    if (openGroupKey) {
      updatePopupTop(openGroupKey);
    }
  }, [openGroupKey]);

  useEffect(() => {
    const handleResize = () => {
      if (openGroupKey) {
        updatePopupTop(openGroupKey);
      }
    };

    window.addEventListener("resize", handleResize);
    return () => {
      window.removeEventListener("resize", handleResize);
      clearCloseTimer();
    };
  }, [openGroupKey]);

  const openGroup = navItems.find((item) => "children" in item && item.key === openGroupKey);

  return (
    <aside className="relative z-20 w-[200px] border-r border-gray-100 bg-white flex flex-col overflow-visible">
      {/* Logo */}
      <div className="h-16 flex items-center px-5 border-b border-gray-100">
        <div className="text-sm font-semibold text-gray-900">Bikeflow</div>
      </div>

      {/* Nav */}
      <nav className="flex-1 py-4 px-3 space-y-0.5">
        {navItems.map((item) => {
          if ("children" in item) {
            const Icon = item.icon;
            const active = getGroupActive(item);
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
                  "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors",
                  active
                    ? "bg-blue-50 text-blue-600 font-medium"
                    : "text-gray-600 hover:bg-gray-50 hover:text-gray-900"
                )}
              >
                <Icon size={18} />
                <span className="flex-1 text-left">{item.label}</span>
                <ChevronRight size={16} />
              </button>
            );
          }

          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onMouseEnter={closeGroupPopupImmediately}
              className={cn(
                "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors",
                active
                  ? "bg-blue-50 text-blue-600 font-medium"
                  : "text-gray-600 hover:bg-gray-50 hover:text-gray-900"
              )}
            >
              <Icon size={18} />
              {item.label}
            </Link>
          );
        })}
      </nav>

      {openGroup && "children" in openGroup ? (
        <div
          onMouseEnter={() => openGroupPopup(openGroup.key)}
          onMouseLeave={scheduleCloseGroupPopupFast}
          className="absolute left-[calc(100%-6px)]"
          style={{ top: popupTop }}
        >
          <div className="relative ml-4 w-[280px] rounded-[24px] border border-gray-100 bg-white p-4 shadow-[0_18px_48px_rgba(15,23,42,0.18)]">
            <div
              className="absolute left-[-8px] h-4 w-4 rotate-45 border-b border-l border-gray-100 bg-white"
              style={{ top: popupConnectorTop + 10 }}
            />
            <div className="space-y-1">
              {openGroup.children.map(({ href, label, icon: Icon }) => {
                const active = pathname === href || pathname.startsWith(`${href}/`);
                return (
                  <Link
                    key={href}
                    href={href}
                    className={cn(
                      "flex items-center gap-3 rounded-2xl px-3 py-3 text-sm transition-colors",
                      active
                        ? "bg-blue-50 text-blue-600 font-medium"
                        : "text-gray-700 hover:bg-gray-50 hover:text-gray-900"
                    )}
                  >
                    <span
                      className={cn(
                        "flex h-9 w-9 items-center justify-center rounded-xl border",
                        active
                          ? "border-blue-100 bg-white text-blue-600"
                          : "border-gray-200 bg-gray-50 text-gray-500"
                      )}
                    >
                      <Icon size={18} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div>{label}</div>
                    </div>
                  </Link>
                );
              })}
            </div>
          </div>
        </div>
      ) : null}

      {/* User */}
      <div className="px-4 py-4 border-t border-gray-100">
        <Link href="/profile" className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 transition hover:bg-gray-50">
          <div className="w-8 h-8 rounded-full bg-gray-200 flex items-center justify-center text-xs text-gray-600 font-medium">
            {(user?.real_name ?? "用").slice(0, 1)}
          </div>
          <div>
            <div className="text-xs font-medium text-gray-900">{user?.real_name ?? "未登录"}</div>
            <div className="text-[10px] text-gray-500">{user?.role ?? ""}</div>
          </div>
        </Link>
      </div>
    </aside>
  );
}
