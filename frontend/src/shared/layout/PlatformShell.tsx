"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Building2,
  ChevronDown,
  FileSearch,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  X,
  type LucideIcon,
} from "lucide-react";
import { UserAvatar, useAuth } from "@/shared/auth";
import { PLATFORM_HOME_PATH } from "@/shared/platform/routing";
import { cn } from "@/shared/lib/utils";
import { ProductLogo } from "@/shared/ui/ProductLogo";

const PLATFORM_NAV_ITEMS: Array<{
  href: string;
  label: string;
  icon: LucideIcon;
  muted?: boolean;
}> = [
  { href: "/platform/companies", label: "客户公司", icon: Building2 },
  { href: "/platform/audit", label: "操作审计", icon: FileSearch, muted: true },
  { href: "/platform/settings", label: "平台设置", icon: Settings, muted: true },
];

export function PlatformShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement | null>(null);
  const displayName = user?.real_name || user?.username || "未登录";
  const activeItem = useMemo(
    () =>
      PLATFORM_NAV_ITEMS.find(
        (item) => pathname === item.href || pathname.startsWith(`${item.href}/`)
      ) ?? PLATFORM_NAV_ITEMS[0],
    [pathname]
  );

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!userMenuOpen) return;

    function handlePointerDown(event: MouseEvent) {
      const target = event.target;
      if (target instanceof Node && userMenuRef.current?.contains(target)) return;
      setUserMenuOpen(false);
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setUserMenuOpen(false);
      }
    }

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [userMenuOpen]);

  async function handleLogout() {
    setUserMenuOpen(false);
    await logout();
  }

  return (
    <div className="relative flex h-screen overflow-hidden bg-[var(--color-canvas)]">
      <PlatformSidebar className="hidden md:flex" />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-[var(--color-hairline)] bg-[var(--color-surface)] px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="inline-flex h-9 w-9 items-center justify-center rounded-md text-[var(--color-ink-muted)] transition-colors hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)] md:hidden"
              aria-label="打开平台后台导航"
            >
              <Menu size={18} />
            </button>
            <div className="min-w-0">
              <p className="label-caps">Platform Admin</p>
              <h1 className="truncate text-[18px] font-semibold text-[var(--color-ink)]">
                {activeItem.label}
              </h1>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <Link href="/dashboard" className="btn-outline hidden h-9 px-3 text-[12px] sm:inline-flex">
              <LayoutDashboard size={14} />
              业务系统
            </Link>
            <div ref={userMenuRef} className="relative">
              <button
                type="button"
                aria-haspopup="menu"
                aria-expanded={userMenuOpen}
                onClick={() => setUserMenuOpen((open) => !open)}
                className="group inline-flex min-w-0 items-center gap-2 rounded-md px-1.5 py-1 transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-surface-muted)]"
              >
                <UserAvatar user={user} size="sm" />
                <span className="hidden max-w-[120px] truncate text-[14px] font-medium text-[var(--color-ink)] sm:inline">
                  {displayName}
                </span>
                <ChevronDown
                  size={16}
                  className={cn(
                    "hidden text-[var(--color-ink-subtle)] transition-transform sm:block",
                    userMenuOpen ? "rotate-180" : ""
                  )}
                />
              </button>

              {userMenuOpen ? (
                <div
                  role="menu"
                  className="absolute right-0 top-full z-50 mt-2 w-[280px] overflow-hidden rounded-lg border border-[var(--color-hairline)] bg-[var(--color-surface)] shadow-[0_18px_60px_rgb(15_23_42_/_0.18)]"
                >
                  <div className="flex items-center gap-3 px-4 py-4">
                    <UserAvatar user={user} size="md" />
                    <div className="min-w-0">
                      <div className="truncate text-[14px] font-medium text-[var(--color-ink)]">
                        {displayName}
                      </div>
                      <div className="mt-1 truncate font-mono text-[12px] text-[var(--color-ink-muted)]">
                        {user?.username ?? "—"}
                      </div>
                    </div>
                  </div>
                  <div className="border-t border-[var(--color-hairline)] py-1">
                    <Link
                      href="/dashboard"
                      role="menuitem"
                      className="flex items-center gap-3 px-4 py-2.5 text-[13px] font-medium text-[var(--color-ink-muted)] transition-colors hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                    >
                      <LayoutDashboard size={16} />
                      业务系统
                    </Link>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => void handleLogout()}
                      className="flex w-full items-center gap-3 px-4 py-2.5 text-left text-[13px] font-medium text-[var(--color-ink-muted)] transition-colors hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                    >
                      <LogOut size={16} />
                      退出登录
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-auto">{children}</main>
      </div>

      <div className={cn("fixed inset-0 z-40 md:hidden", mobileOpen ? "" : "pointer-events-none")}>
        <button
          type="button"
          aria-label="关闭平台后台导航蒙层"
          onClick={() => setMobileOpen(false)}
          className={cn(
            "absolute inset-0 bg-[color:hsl(220_14%_10%_/_0.26)] backdrop-blur-[2px] transition-opacity duration-300",
            mobileOpen ? "opacity-100" : "opacity-0"
          )}
        />
        <div
          className={cn(
            "absolute inset-y-0 left-0 transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)]",
            mobileOpen ? "translate-x-0" : "-translate-x-full"
          )}
        >
          <PlatformSidebar mobile onClose={() => setMobileOpen(false)} />
        </div>
      </div>
    </div>
  );
}

function PlatformSidebar({
  mobile = false,
  className,
  onClose,
}: {
  mobile?: boolean;
  className?: string;
  onClose?: () => void;
}) {
  const pathname = usePathname();

  function isActive(href: string) {
    return pathname === href || pathname.startsWith(`${href}/`);
  }

  return (
    <aside
      className={cn(
        "relative z-20 h-full w-[264px] shrink-0 flex-col border-r border-[var(--color-sidebar-hairline)] bg-[var(--color-sidebar)] text-[var(--color-sidebar-ink)]",
        className,
        mobile ? "flex max-w-[88vw] shadow-[0_24px_48px_-18px_rgba(12,13,16,0.24)]" : ""
      )}
    >
      <div className="flex min-h-16 items-center justify-between border-b border-[var(--color-sidebar-hairline)] px-4">
        <Link
          href={PLATFORM_HOME_PATH}
          onClick={onClose}
          className="group flex min-w-0 items-center gap-2 rounded-md px-1 py-1 transition-colors hover:bg-[var(--color-sidebar-hover)]"
        >
          <ProductLogo alt="" priority className="h-8 w-auto shrink-0" />
          <span className="min-w-0 truncate text-[16px] font-semibold">平台后台</span>
        </Link>
        {mobile ? (
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1.5 text-[var(--color-sidebar-ink-subtle)] transition-colors hover:bg-[var(--color-sidebar-hover)] hover:text-[var(--color-sidebar-ink)]"
            aria-label="关闭平台后台导航"
          >
            <X size={16} />
          </button>
        ) : null}
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="平台后台功能">
        {PLATFORM_NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = isActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onClose}
              className={cn(
                "group flex min-h-9 items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                active
                  ? "bg-[var(--color-sidebar-active)] text-[var(--color-sidebar-ink)]"
                  : "text-[var(--color-sidebar-ink-muted)] hover:bg-[var(--color-sidebar-hover)] hover:text-[var(--color-sidebar-ink)]"
              )}
            >
              <Icon
                size={16}
                className={active ? "text-[var(--color-sidebar-ink-muted)]" : "text-[var(--color-sidebar-ink-subtle)]"}
              />
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
              {item.muted ? (
                <span className="rounded-full bg-[var(--color-surface)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--color-ink-subtle)]">
                  预留
                </span>
              ) : null}
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}
