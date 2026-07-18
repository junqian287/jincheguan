"use client";

import { cloneElement, isValidElement, useEffect, useMemo, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import {
  Bell,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Lock,
  LogOut,
  PanelLeftClose,
  Settings,
  Sparkles,
  UserRound,
} from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { UserAvatar, useAuth } from "@/shared/auth";
import { PageTabs } from "@/shared/layout/PageTabs";
import { Sidebar } from "@/shared/layout/Sidebar";
import {
  buildPageTabFromRoute,
  closePageTab,
  usePageTabs,
} from "@/shared/layout/workspaceTabs";
import { canAccessPath, hasPermission } from "@/shared/auth/permissions";
import { ProductLogo } from "@/shared/ui/ProductLogo";
import { cn } from "@/shared/lib/utils";
import { useDashboardOverview } from "@/features/reporting/hooks/useDashboard";

const SCROLL_STATE_PREFIX = "jincheguan.pageScroll.v1";

type BreadcrumbItem = {
  label: string;
  href?: string;
};

const ROUTE_BREADCRUMBS: Array<{ path: string; items: BreadcrumbItem[] }> = [
  { path: "/dashboard", items: [{ label: "经营总览" }] },
  { path: "/assistant", items: [{ label: "云车管 AI 助手" }] },
  { path: "/inventory/vehicles", items: [{ label: "商品" }, { label: "车型" }] },
  { path: "/inventory/accessories", items: [{ label: "商品" }, { label: "配件" }] },
  { path: "/inventory/batteries", items: [{ label: "商品" }, { label: "电瓶" }] },
  { path: "/reference/brands", items: [{ label: "资料" }, { label: "品牌管理" }] },
  { path: "/reference/color-groups", items: [{ label: "资料" }, { label: "颜色管理" }] },
  { path: "/counterparties", items: [{ label: "资料" }, { label: "往来对象" }] },
  { path: "/stock/warehouses", items: [{ label: "库存" }, { label: "存货仓库" }] },
  { path: "/stock", items: [{ label: "库存" }, { label: "库存查看" }] },
  { path: "/purchase-order", items: [{ label: "采购" }, { label: "采购下单" }] },
  { path: "/stock-in", items: [{ label: "采购" }, { label: "采购入库" }] },
  { path: "/purchase-return", items: [{ label: "采购" }, { label: "采购退货" }] },
  { path: "/purchase-exchange", items: [{ label: "采购" }, { label: "采购换货" }] },
  { path: "/purchase-documents", items: [{ label: "采购" }, { label: "采购单据" }] },
  { path: "/stock-out", items: [{ label: "销售" }, { label: "销售出库" }] },
  { path: "/sales-return", items: [{ label: "销售" }, { label: "销售退货" }] },
  { path: "/sales-exchange", items: [{ label: "销售" }, { label: "销售换货" }] },
  { path: "/sales-documents", items: [{ label: "销售" }, { label: "销售单据" }] },
  { path: "/wholesale-out", items: [{ label: "批发" }, { label: "批发出库" }] },
  { path: "/wholesale-return", items: [{ label: "批发" }, { label: "批发退货" }] },
  { path: "/wholesale-exchange", items: [{ label: "批发" }, { label: "批发换货" }] },
  { path: "/wholesale-documents", items: [{ label: "批发" }, { label: "批发单据" }] },
  { path: "/vehicle-status", items: [{ label: "车辆状态" }] },
  { path: "/profit", items: [{ label: "利润" }] },
  { path: "/inspection", items: [{ label: "验车" }] },
  { path: "/finance", items: [{ label: "财务" }, { label: "经营收支" }] },
  { path: "/accounts", items: [{ label: "财务" }, { label: "资金账户" }] },
  { path: "/settings/profile", items: [{ label: "设置" }, { label: "用户信息" }] },
  { path: "/settings/business", items: [{ label: "设置" }, { label: "经营参数" }] },
  { path: "/settings/warehouses", items: [{ label: "设置" }, { label: "存货仓库" }] },
  { path: "/settings", items: [{ label: "设置" }] },
  { path: "/system-users", items: [{ label: "设置" }, { label: "系统账号" }] },
  { path: "/audit-logs", items: [{ label: "设置" }, { label: "操作审计" }] },
  { path: "/profile", items: [{ label: "个人中心" }] },
];

const ORDER_WORKSPACE_PATHS = [
  "/purchase-order",
  "/stock-in",
  "/purchase-return",
  "/purchase-exchange",
  "/stock-out",
  "/sales-return",
  "/sales-exchange",
  "/wholesale-out",
  "/wholesale-return",
  "/wholesale-exchange",
] as const;

function getBreadcrumbItems(pathname: string): BreadcrumbItem[] {
  const matched = [...ROUTE_BREADCRUMBS]
    .sort((a, b) => b.path.length - a.path.length)
    .find(({ path }) => pathname === path || pathname.startsWith(`${path}/`));
  if (matched) return matched.items;
  return [{ label: "经营总览" }];
}

function getServiceDaysRemaining(serviceExpiresAt: string | null | undefined) {
  if (!serviceExpiresAt) return null;
  const end = new Date(serviceExpiresAt).getTime();
  if (Number.isNaN(end)) return null;
  const remaining = end - Date.now();
  return Math.max(0, Math.ceil(remaining / (24 * 60 * 60 * 1000)));
}

function isCompanyAccessBlocked(user: ReturnType<typeof useAuth>["user"]) {
  const access = user?.company_access;
  if (!access || user?.is_platform_admin) return false;
  if (access.status === "停用") return true;
  if (access.status === "正式") {
    const end = access.service_expires_at ? new Date(access.service_expires_at).getTime() : null;
    return end !== null && Number.isFinite(end) && end <= Date.now();
  }
  return false;
}

export function AppShell({
  children,
  assistantPanel,
}: {
  children: React.ReactNode;
  assistantPanel?: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { user, logout } = useAuth();
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [desktopSidebarCollapsed, setDesktopSidebarCollapsed] = useState(false);
  const [assistantDrawerOpen, setAssistantDrawerOpen] = useState(false);
  const mainRef = useRef<HTMLElement | null>(null);
  const canAccess = canAccessPath(user, pathname);
  const companyAccessBlocked = isCompanyAccessBlocked(user);
  const serviceDaysRemaining =
    user?.company_access?.status === "正式"
      ? getServiceDaysRemaining(user.company_access.service_expires_at)
      : null;
  const currentSearch = searchParams.toString();
  const currentHref = currentSearch ? `${pathname}?${currentSearch}` : pathname;
  const currentTab = useMemo(
    () => buildPageTabFromRoute(pathname, currentSearch),
    [currentSearch, pathname]
  );
  const { tabs: pageTabs, setTabs: setPageTabs } = usePageTabs(currentTab, user);
  const isSettingsWorkspace = pathname === "/settings" || pathname.startsWith("/settings/");
  const isAssistantWorkspace = pathname === "/assistant" || pathname.startsWith("/assistant/");
  const isOrderWorkspace = ORDER_WORKSPACE_PATHS.some(
    (path) => pathname === path || pathname.startsWith(`${path}/`)
  );
  const showAssistant = Boolean(user) && !companyAccessBlocked && !isAssistantWorkspace;
  const assistantAvailable = showAssistant && Boolean(assistantPanel);

  useEffect(() => {
    setMobileSidebarOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!assistantAvailable) {
      setAssistantDrawerOpen(false);
    }
  }, [assistantAvailable]);

  function handleMenuClick() {
    if (window.matchMedia("(min-width: 768px)").matches) {
      setDesktopSidebarCollapsed((collapsed) => !collapsed);
      return;
    }
    setMobileSidebarOpen(true);
  }

  function handlePageTabClose(key: string) {
    const next = closePageTab(pageTabs, key, currentTab.key);
    setPageTabs(next.tabs);
    if (next.activeHref !== currentHref) {
      router.push(next.activeHref);
    }
  }

  useEffect(() => {
    const mainElement = mainRef.current;
    if (!mainElement) return;
    const scrollRoot = mainElement;

    const storageKey = `${SCROLL_STATE_PREFIX}.${currentHref}`;
    let frame = window.requestAnimationFrame(() => {
      try {
        const raw = window.sessionStorage.getItem(storageKey);
        const top = raw ? Number(raw) : 0;
        if (Number.isFinite(top)) {
          scrollRoot.scrollTo({ top });
        }
      } catch {
        // Scroll restoration is a convenience; the page should still render if storage is unavailable.
      }
    });

    function storeScrollPosition() {
      window.cancelAnimationFrame(frame);
      frame = window.requestAnimationFrame(() => {
        try {
          window.sessionStorage.setItem(storageKey, String(scrollRoot.scrollTop));
        } catch {
          // Ignore storage failures.
        }
      });
    }

    scrollRoot.addEventListener("scroll", storeScrollPosition, { passive: true });

    return () => {
      window.cancelAnimationFrame(frame);
      try {
        window.sessionStorage.setItem(storageKey, String(scrollRoot.scrollTop));
      } catch {
        // Ignore storage failures.
      }
      scrollRoot.removeEventListener("scroll", storeScrollPosition);
    };
  }, [currentHref]);

  if (isSettingsWorkspace) {
    return (
      <div className="relative h-screen overflow-hidden bg-[var(--color-canvas)]">
        <main ref={mainRef} className="h-full min-w-0 overflow-hidden">
          {companyAccessBlocked ? (
            <CompanyAccessBlockedState />
          ) : canAccess ? (
            children
          ) : (
            <NoAccessState />
          )}
        </main>
      </div>
    );
  }

  return (
    <div className="relative flex h-screen flex-col overflow-hidden bg-[var(--color-canvas)]">
      <TopBar
        breadcrumbItems={getBreadcrumbItems(pathname)}
        hideBreadcrumb={isOrderWorkspace}
        user={user}
        sidebarCollapsed={desktopSidebarCollapsed}
        assistantAvailable={assistantAvailable}
        assistantOpen={assistantDrawerOpen}
        onMenuClick={handleMenuClick}
        onAssistantToggle={() => setAssistantDrawerOpen((open) => !open)}
        onLogout={logout}
      />

      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {/* Desktop sidebar */}
        <div className="hidden md:flex md:flex-shrink-0">
          <Sidebar
            collapsed={desktopSidebarCollapsed}
          />
        </div>

        {/* Mobile drawer */}
        <div className={`fixed inset-0 z-40 md:hidden ${mobileSidebarOpen ? "" : "pointer-events-none"}`}>
          <button
            type="button"
            aria-label="关闭导航菜单蒙层"
            onClick={() => setMobileSidebarOpen(false)}
            className={`absolute inset-0 bg-[color:hsl(220_14%_10%_/_0.26)] backdrop-blur-[2px] transition-opacity duration-300 ${
              mobileSidebarOpen ? "opacity-100" : "opacity-0"
            }`}
          />
          <div
            className={`absolute inset-y-0 left-0 transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] ${
              mobileSidebarOpen ? "translate-x-0" : "-translate-x-full"
            }`}
          >
            <Sidebar
              mobile
              onNavigate={() => setMobileSidebarOpen(false)}
              onClose={() => setMobileSidebarOpen(false)}
            />
          </div>
        </div>

        <div className="relative flex min-w-0 flex-1 flex-col overflow-hidden">
          <PageTabs
            tabs={pageTabs}
            activeKey={currentTab.key}
            onClose={handlePageTabClose}
          />

          <main ref={mainRef} className="relative min-h-0 min-w-0 flex-1 overflow-auto">
            {companyAccessBlocked ? (
              <CompanyAccessBlockedState />
            ) : canAccess ? (
              <div className="flex h-full flex-col">
                {serviceDaysRemaining !== null ? <ServiceBanner daysRemaining={serviceDaysRemaining} /> : null}
                {children}
              </div>
            ) : (
              <NoAccessState />
            )}
          </main>
        </div>
      </div>
      {assistantPanel ? (
        <AssistantSideDrawer
          open={assistantAvailable && assistantDrawerOpen}
          panel={assistantPanel}
          onClose={() => setAssistantDrawerOpen(false)}
        />
      ) : null}
    </div>
  );
}

function TopBar({
  breadcrumbItems,
  hideBreadcrumb,
  user,
  sidebarCollapsed,
  assistantAvailable,
  assistantOpen,
  onMenuClick,
  onAssistantToggle,
  onLogout,
}: {
  breadcrumbItems: BreadcrumbItem[];
  hideBreadcrumb: boolean;
  user: ReturnType<typeof useAuth>["user"];
  sidebarCollapsed: boolean;
  assistantAvailable: boolean;
  assistantOpen: boolean;
  onMenuClick: () => void;
  onAssistantToggle: () => void;
  onLogout: () => Promise<void>;
}) {
  const displayName = user?.real_name || user?.username || "未登录";
  const [helpMenuOpen, setHelpMenuOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const helpMenuRef = useRef<HTMLDivElement | null>(null);
  const userMenuRef = useRef<HTMLDivElement | null>(null);
  const notificationMenuRef = useRef<HTMLDivElement | null>(null);
  const canLoadTodos = hasPermission(user, "finance.manage");
  const { data: dashboardOverview } = useDashboardOverview(canLoadTodos);
  const todoItems = dashboardOverview?.todo_items ?? [];
  const todoCount = todoItems.reduce((sum, item) => sum + item.count, 0);

  useEffect(() => {
    if (!helpMenuOpen && !userMenuOpen && !notificationOpen) return;

    function handlePointerDown(event: MouseEvent) {
      const target = event.target;
      if (target instanceof Node && helpMenuRef.current?.contains(target)) return;
      if (target instanceof Node && userMenuRef.current?.contains(target)) return;
      if (target instanceof Node && notificationMenuRef.current?.contains(target)) return;
      setHelpMenuOpen(false);
      setUserMenuOpen(false);
      setNotificationOpen(false);
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setHelpMenuOpen(false);
        setUserMenuOpen(false);
        setNotificationOpen(false);
      }
    }

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [helpMenuOpen, notificationOpen, userMenuOpen]);

  function handleHelpButtonClick() {
    setNotificationOpen(false);
    setUserMenuOpen(false);
    setHelpMenuOpen((open) => !open);
  }

  function handleUserMenuButtonClick() {
    setNotificationOpen(false);
    setHelpMenuOpen(false);
    setUserMenuOpen((open) => !open);
  }

  function handleNotificationButtonClick() {
    setHelpMenuOpen(false);
    setUserMenuOpen(false);
    setNotificationOpen((open) => !open);
  }

  async function handleLogout() {
    setNotificationOpen(false);
    setUserMenuOpen(false);
    await onLogout();
  }

  return (
    <header className="z-30 flex h-16 shrink-0 items-center border-b border-[var(--color-hairline)] bg-[var(--color-surface)]">
      <div
        className={`flex h-full shrink-0 items-center gap-3 border-r border-[var(--color-hairline)] px-4 ${
          sidebarCollapsed ? "md:w-16 md:justify-center md:px-0" : "md:w-[252px] md:justify-between"
        }`}
      >
        {sidebarCollapsed ? (
          <button
            type="button"
            onClick={onMenuClick}
            aria-label="展开导航"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-md bg-white shadow-[inset_0_0_0_1px_var(--color-hairline-strong)] transition-transform duration-[var(--duration-fast)] hover:scale-[1.03] active:scale-[0.97]"
          >
            <ProductLogo mark alt="" className="h-full w-full" />
          </button>
        ) : (
          <>
            <Link
              href="/dashboard"
              aria-label="云车管首页"
              className="group flex min-w-0 items-center rounded-md px-1 py-1 transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-surface-muted)]"
            >
              <ProductLogo alt="" priority className="h-8 w-auto" />
              <span className="sr-only">云车管</span>
            </Link>
            <button
              type="button"
              onClick={onMenuClick}
              aria-label="收起导航"
              title="收起导航"
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-[var(--color-ink-muted)] transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
            >
              <PanelLeftClose size={18} />
            </button>
          </>
        )}
      </div>

      <div className="flex min-w-0 flex-1 items-center justify-between gap-4 px-4 sm:px-6">
        {!hideBreadcrumb && breadcrumbItems.length > 0 ? (
          <nav aria-label="当前位置" className="min-w-0">
            <ol className="flex min-w-0 items-center gap-2 text-[14px] font-medium">
              {breadcrumbItems.map((item, index) => {
                const isLast = index === breadcrumbItems.length - 1;
                return (
                  <li key={`${item.label}-${index}`} className="flex min-w-0 items-center gap-2">
                    {item.href && !isLast ? (
                      <Link
                        href={item.href}
                        className="truncate text-[var(--color-ink-muted)] transition-colors hover:text-[var(--color-ink)]"
                      >
                        {item.label}
                      </Link>
                    ) : (
                      <span
                        className={isLast ? "truncate text-[var(--color-ink)]" : "truncate text-[var(--color-ink-muted)]"}
                      >
                        {item.label}
                      </span>
                    )}
                    {!isLast ? (
                      <ChevronRight size={15} className="shrink-0 text-[var(--color-ink-subtle)]" />
                    ) : null}
                  </li>
                );
              })}
            </ol>
          </nav>
        ) : null}

        <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-3">
          {assistantAvailable ? (
            <button
              type="button"
              aria-label={assistantOpen ? "关闭 AI 助理" : "打开 AI 助理"}
              title={assistantOpen ? "关闭 AI 助理" : "打开 AI 助理"}
              onClick={onAssistantToggle}
              className={cn(
                "inline-flex h-9 w-9 items-center justify-center rounded-md transition-colors duration-[var(--duration-fast)]",
                assistantOpen
                  ? "bg-[var(--color-ink)] text-white"
                  : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
              )}
            >
              <Sparkles size={20} strokeWidth={1.8} />
            </button>
          ) : null}
          <div ref={notificationMenuRef} className="relative">
            <button
              type="button"
              aria-label="待办通知"
              title="待办通知"
              aria-haspopup="menu"
              aria-expanded={notificationOpen}
              onClick={handleNotificationButtonClick}
              className={cn(
                "relative inline-flex h-9 w-9 items-center justify-center rounded-md transition-colors duration-[var(--duration-fast)]",
                notificationOpen
                  ? "bg-[var(--color-surface-muted)] text-[var(--color-ink)]"
                  : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
              )}
            >
              <Bell size={19} />
              {todoCount > 0 ? (
                <span className="absolute right-1 top-1 min-w-4 rounded-full bg-[var(--color-danger)] px-1 text-center text-[10px] font-semibold leading-4 text-white">
                  {todoCount > 99 ? "99+" : todoCount}
                </span>
              ) : null}
            </button>
            {notificationOpen ? (
              <div
                role="menu"
                className="absolute right-0 top-11 z-50 w-72 overflow-hidden rounded-md border border-[var(--color-hairline)] bg-[var(--color-surface)] shadow-[0_18px_45px_rgba(15,23,42,0.14)]"
              >
                <div className="border-b border-[var(--color-hairline)] px-4 py-3">
                  <div className="text-sm font-semibold text-[var(--color-ink)]">待办中心</div>
                  <div className="mt-0.5 text-xs text-[var(--color-ink-muted)]">
                    {todoCount > 0 ? `${todoCount} 项待处理` : "暂无待办"}
                  </div>
                </div>
                <div className="max-h-80 overflow-y-auto py-1">
                  {todoItems.length > 0 ? (
                    todoItems.map((item) => (
                      <Link
                        key={item.key}
                        href={item.href}
                        role="menuitem"
                        onClick={() => setNotificationOpen(false)}
                        className="flex items-center justify-between gap-3 px-4 py-3 text-sm transition-colors hover:bg-[var(--color-surface-muted)]"
                      >
                        <span className="min-w-0 truncate text-[var(--color-ink)]">{item.label}</span>
                        <span className="shrink-0 rounded-full bg-[var(--color-danger-wash)] px-2 py-0.5 text-xs font-semibold text-[var(--color-danger)]">
                          {item.count}
                        </span>
                      </Link>
                    ))
                  ) : (
                    <div className="px-4 py-6 text-center text-sm text-[var(--color-ink-muted)]">
                      暂无待处理事项
                    </div>
                  )}
                </div>
              </div>
            ) : null}
          </div>
          <div ref={helpMenuRef} className="relative">
            <button
              type="button"
              aria-label="帮助与微信支持"
              title="帮助与微信支持"
              aria-haspopup="dialog"
              aria-expanded={helpMenuOpen}
              onClick={handleHelpButtonClick}
              className={cn(
                "inline-flex h-9 w-9 items-center justify-center rounded-md transition-colors duration-[var(--duration-fast)]",
                helpMenuOpen
                  ? "bg-[var(--color-surface-muted)] text-[var(--color-ink)]"
                  : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
              )}
            >
              <CircleHelp size={20} />
            </button>

            {helpMenuOpen ? (
              <div
                role="dialog"
                aria-label="微信支持"
                className="absolute right-0 top-full z-50 mt-2 w-[248px] overflow-hidden rounded-lg border border-[var(--color-hairline)] bg-[var(--color-surface)] p-4 text-center shadow-[0_18px_60px_rgb(15_23_42_/_0.18)]"
              >
                <div className="text-[14px] font-semibold text-[var(--color-ink)]">微信支持</div>
                <div className="mt-3 rounded-md border border-[var(--color-hairline)] bg-white p-2">
                  <Image
                    src="/contact/wechat-friend-qr.png"
                    alt="云车管微信支持二维码"
                    width={180}
                    height={180}
                    sizes="180px"
                    priority
                    className="h-auto w-full"
                  />
                </div>
              </div>
            ) : null}
          </div>
          <div ref={userMenuRef} className="relative">
            <button
              type="button"
              aria-haspopup="menu"
              aria-expanded={userMenuOpen}
              onClick={handleUserMenuButtonClick}
              className="group inline-flex min-w-0 items-center gap-2 rounded-md px-1.5 py-1 transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-surface-muted)]"
            >
              <UserAvatar user={user} size="sm" />
              <span className="hidden max-w-[120px] truncate text-[14px] font-medium text-[var(--color-ink)] sm:inline">
                {displayName}
              </span>
              <ChevronDown
                size={16}
                className={`hidden text-[var(--color-ink-subtle)] transition-transform sm:block ${
                  userMenuOpen ? "rotate-180" : ""
                }`}
              />
            </button>

            {userMenuOpen ? (
              <div
                role="menu"
                className="absolute right-0 top-full z-50 mt-2 w-[292px] overflow-hidden rounded-lg border border-[var(--color-hairline)] bg-[var(--color-surface)] shadow-[0_18px_60px_rgb(15_23_42_/_0.18)]"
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
                    <div className="mt-1 truncate text-[12px] text-[var(--color-ink-subtle)]">
                      {user?.company_name || user?.role || "—"}
                    </div>
                  </div>
                </div>

                <div className="border-t border-[var(--color-hairline)] py-1">
                  <UserMenuLink href="/settings/profile" icon={<UserRound size={16} />}>
                    用户信息
                  </UserMenuLink>
                  <UserMenuLink href="/settings" icon={<Settings size={16} />}>
                    设置
                  </UserMenuLink>
                </div>

                <div className="border-t border-[var(--color-hairline)] py-1">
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
      </div>
    </header>
  );
}

function AssistantSideDrawer({
  open,
  panel,
  onClose,
}: {
  open: boolean;
  panel: React.ReactNode;
  onClose: () => void;
}) {
  useEffect(() => {
    if (!open) return;
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [onClose, open]);

  return (
    <div className={cn("fixed inset-0 z-50", open ? "" : "pointer-events-none")}>
      <button
        type="button"
        aria-label="关闭 AI 助理抽屉"
        onClick={onClose}
        className={cn(
          "absolute inset-0 bg-[color:hsl(220_14%_10%_/_0.20)] backdrop-blur-[2px] transition-opacity duration-300",
          open ? "opacity-100" : "opacity-0"
        )}
      />
      <aside
        aria-label="AI 助理抽屉"
        className={cn(
          "absolute inset-y-0 right-0 flex w-[min(460px,100vw)] flex-col border-l border-[var(--color-hairline)] bg-[var(--color-surface)] shadow-[0_24px_80px_rgb(15_23_42_/_0.24)] transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)]",
          open ? "translate-x-0" : "translate-x-full"
        )}
      >
        {renderAssistantPanel(panel, onClose)}
      </aside>
    </div>
  );
}

function renderAssistantPanel(panel: React.ReactNode, onClose: () => void) {
  if (isValidElement<{ onClose?: () => void }>(panel)) {
    return cloneElement(panel, { onClose });
  }
  return panel;
}

function UserMenuLink({
  href,
  icon,
  children,
}: {
  href: string;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      role="menuitem"
      className="flex items-center gap-3 px-4 py-2.5 text-[13px] font-medium text-[var(--color-ink-muted)] transition-colors hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
    >
      {icon}
      {children}
    </Link>
  );
}

function CompanyAccessBlockedState() {
  return (
    <div className="flex h-full items-center justify-center px-8">
      <div className="card-editorial max-w-md px-10 py-14 text-center">
        <div className="mx-auto mb-6 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--color-warning-wash)] text-[var(--color-warning)]">
          <Lock size={20} strokeWidth={1.6} />
        </div>
        <h1 className="text-[28px]">当前公司暂不可用</h1>
        <p className="mx-auto mt-3 max-w-xs text-[13.5px] leading-6 text-[var(--color-ink-muted)] text-balance">
          当前公司服务已到期或账号已停用，请联系平台续费或开通后继续使用。
        </p>
        <p className="mt-6 text-[13px] font-medium text-[var(--color-ink)]">请微信联系平台开通。</p>
      </div>
    </div>
  );
}

function ServiceBanner({ daysRemaining }: { daysRemaining: number }) {
  const isEnded = daysRemaining <= 0;
  return (
    <div className="sticky top-0 z-20 border-b border-[var(--color-hairline)] bg-[var(--color-surface)]/90 backdrop-blur-md">
      <div className="flex flex-col gap-2 px-6 py-2.5 text-[13px] md:flex-row md:items-center md:justify-between md:px-10">
        <div className="flex items-center gap-2.5">
          <span className="dot-pulse text-[var(--color-accent)]" />
          <span className="text-[var(--color-ink)]">
            {isEnded ? (
              <>
                <span className="font-medium">服务已到期</span>
                <span className="ml-2 text-[var(--color-ink-muted)]">· 继续使用请联系平台续费</span>
              </>
            ) : (
              <>
                服务剩余{" "}
                <span className="tabular-nums font-mono font-medium text-[var(--color-ink)]">
                  {daysRemaining}
                </span>{" "}
                天
                <span className="ml-2 text-[var(--color-ink-muted)]">· 到期前请联系平台续费</span>
              </>
            )}
          </span>
        </div>
        <span className="self-start rounded-full px-3 py-1 text-[12px] font-medium text-[var(--color-accent)] md:self-auto">
          微信联系续费
        </span>
      </div>
    </div>
  );
}

function NoAccessState({
  title = "当前角色无权访问该模块",
  description = "请联系超级管理员调整账号角色，或切换到拥有对应权限的账号继续操作。",
}: {
  title?: string;
  description?: string;
}) {
  return (
    <div className="flex h-full items-center justify-center px-8">
      <div className="card-editorial max-w-md px-10 py-14 text-center">
        <div className="mx-auto mb-6 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--color-accent-wash)] text-[var(--color-accent)]">
          <Lock size={20} strokeWidth={1.6} />
        </div>
        <h1 className="text-[28px]">{title}</h1>
        <p className="mx-auto mt-3 max-w-xs text-[13.5px] leading-6 text-[var(--color-ink-muted)] text-balance">
          {description}
        </p>
      </div>
    </div>
  );
}
