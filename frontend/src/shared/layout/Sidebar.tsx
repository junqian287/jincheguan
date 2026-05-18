"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ArrowUpDown,
  ArrowLeft,
  Building2,
  ChevronRight,
  FileSearch,
  LayoutGrid,
  Settings,
  Shield,
  SlidersHorizontal,
  Warehouse,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/shared/auth";
import {
  useNavigationItems,
  useUpdateNavigationItems,
} from "@/shared/layout/hooks/useNavigation";
import {
  canAccessNavKey,
  canAccessPath,
  hasPermission,
} from "@/shared/auth/permissions";
import {
  DEFAULT_NAV_KEYS,
  NAV_GROUP_BY_KEY,
  NAV_ITEM_MAP,
} from "@/shared/layout/navigationConfig";
import { NavigationOrderDialog } from "@/shared/layout/NavigationOrderDialog";
import type { NavigationItem } from "@/shared/layout/types/navigation";
import { cn } from "@/shared/lib/utils";

interface SettingsPanelItem {
  key: string;
  label: string;
  description: string;
  icon: LucideIcon;
  href?: string;
}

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
  const updateNavigationMutation = useUpdateNavigationItems();
  const [openGroupKeys, setOpenGroupKeys] = useState<string[]>([]);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [activeSettingsKey, setActiveSettingsKey] = useState("navigation-order");
  const [navigationOrderOpen, setNavigationOrderOpen] = useState(false);

  const orderedKeys: string[] = navigationItems?.map((item) => item.key) ?? [...DEFAULT_NAV_KEYS];
  const normalizedOrderedKeys = orderedKeys
    .filter((key) => key !== "wholesale")
    .filter((key) => key !== "counterparties")
    .filter((key) => key !== "settings")
    .filter((key) => !(key === "accounts" && orderedKeys.includes("finance")))
    .filter((key) => !(key === "system-users" && orderedKeys.includes("settings")));
  const visibleKeys = ["dashboard", ...normalizedOrderedKeys.filter((key) => key !== "dashboard")]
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

  const settingsItems = useMemo(() => {
    const items: Array<SettingsPanelItem | null> = [
        {
          key: "navigation-order",
          label: "导航顺序",
          description: "调整左侧主导航模块的显示顺序。",
          icon: LayoutGrid,
        },
        hasPermission(user, "business_settings.manage")
          ? {
              key: "business",
              label: "经营参数",
              description: "维护库存预警、收支分类和付款方式。",
              icon: SlidersHorizontal,
              href: "/settings/business",
            }
          : null,
        hasPermission(user, "warehouses.manage")
          ? {
              key: "warehouses",
              label: "存货仓库",
              description: "管理主仓库、分仓库与业务仓库。",
              icon: Warehouse,
              href: "/stock/warehouses",
            }
          : null,
        hasPermission(user, "users.manage")
          ? {
              key: "system-users",
              label: "系统账号",
              description: "维护员工账号、角色和授权。",
              icon: Shield,
              href: "/system-users",
            }
          : null,
        user?.is_platform_admin
          ? {
              key: "platform-companies",
              label: "平台开户",
              description: "开通客户公司、试用和正式访问权限。",
              icon: Building2,
              href: "/platform/companies",
            }
          : null,
        hasPermission(user, "audit.view")
          ? {
              key: "audit",
              label: "操作审计",
              description: "查看操作记录和关键数据变更。",
              icon: FileSearch,
              href: "/audit-logs",
            }
          : null,
      ];
    return items.filter((item): item is SettingsPanelItem => item != null);
  }, [user]);
  const activeSettingsItem =
    settingsItems.find((item) => item.key === activeSettingsKey) ?? settingsItems[0] ?? null;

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

  useEffect(() => {
    if (settingsItems.some((item) => item.key === activeSettingsKey)) return;
    setActiveSettingsKey(settingsItems[0]?.key ?? "navigation-order");
  }, [activeSettingsKey, settingsItems]);

  useEffect(() => {
    setSettingsOpen(false);
    setNavigationOrderOpen(false);
  }, [pathname]);

  function toggleGroup(key: string) {
    setOpenGroupKeys((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key]
    );
  }

  function openSettingsPanel() {
    const currentSettingsItem = settingsItems.find((item) => item.href && isPathActive(item.href));
    setActiveSettingsKey(currentSettingsItem?.key ?? settingsItems[0]?.key ?? "navigation-order");
    setSettingsOpen(true);
  }

  function handleNavigationOrderSave(items: NavigationItem[]) {
    updateNavigationMutation.mutate(
      items.map((item, index) => ({ key: item.key, sort_order: index })),
      { onSuccess: () => setNavigationOrderOpen(false) }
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

      {/* Account */}
      <div className="relative flex min-h-[74px] items-center gap-2 border-b border-[color:var(--color-sidebar-hairline)] px-3 py-3">
        <Link
          href="/profile"
          onClick={onNavigate}
          className="group flex min-w-0 flex-1 items-center gap-2.5 rounded-md px-2 py-2 transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-sidebar-hover)]"
        >
          <div className="relative flex h-9 w-9 flex-shrink-0 items-center justify-center overflow-hidden rounded-full bg-[var(--color-sidebar-active)] text-[13px] font-medium text-[var(--color-sidebar-ink)] shadow-[inset_0_0_0_1px_var(--color-sidebar-hairline)]">
            <span>{(user?.real_name ?? "用").slice(0, 1)}</span>
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[13px] font-medium text-[var(--color-sidebar-ink)]">
              {user?.real_name ?? "未登录"}
            </div>
            <div className="mt-[3px] flex items-center gap-1.5 truncate text-[11px] text-[var(--color-sidebar-ink-subtle)]">
              <span className="dot-pulse text-[color:hsl(155_45%_42%)]" style={{ width: 6, height: 6 }} />
              <span className="truncate">{user?.role ?? ""}</span>
            </div>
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
      <nav className="flex-1 space-y-1 overflow-y-auto px-3 pb-4 pt-3">
        <div className="label-caps-sidebar mb-2 px-2.5">模块</div>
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
              className={cn(navRowClass, active ? activeRowClass : inactiveRowClass)}
            >
              <Icon size={16} className={active ? activeIconClass : inactiveIconClass} />
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Settings launcher */}
      <div className="px-3 pb-3 pt-1">
        <button
          type="button"
          onClick={openSettingsPanel}
          className={cn(navRowClass, settingsOpen ? activeRowClass : inactiveRowClass)}
          aria-label="打开设置"
        >
          <Settings
            size={16}
            className={settingsOpen ? activeIconClass : inactiveIconClass}
          />
          <span className="min-w-0 flex-1 truncate text-left">设置</span>
        </button>
      </div>

      {settingsOpen ? (
        <SettingsPanelDialog
          items={settingsItems}
          activeItem={activeSettingsItem}
          activeKey={activeSettingsKey}
          navigationItems={navigationItems ?? []}
          onSelect={setActiveSettingsKey}
          onClose={() => setSettingsOpen(false)}
          onOpenNavigationOrder={() => setNavigationOrderOpen(true)}
        />
      ) : null}

      <NavigationOrderDialog
        open={navigationOrderOpen}
        items={navigationItems ?? []}
        isSaving={updateNavigationMutation.isPending}
        onClose={() => setNavigationOrderOpen(false)}
        onSave={handleNavigationOrderSave}
      />
    </aside>
  );
}

function SettingsPanelDialog({
  items,
  activeItem,
  activeKey,
  navigationItems,
  onSelect,
  onClose,
  onOpenNavigationOrder,
}: {
  items: SettingsPanelItem[];
  activeItem: SettingsPanelItem | null;
  activeKey: string;
  navigationItems: NavigationItem[];
  onSelect: (key: string) => void;
  onClose: () => void;
  onOpenNavigationOrder: () => void;
}) {
  return (
    <div className="fixed inset-0 z-40 overflow-y-auto p-3 animate-fade-in">
      <button
        type="button"
        aria-label="关闭设置面板蒙层"
        className="absolute inset-0 cursor-default backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.42)" }}
        onClick={onClose}
      />
      <div className="relative flex min-h-full items-center justify-center">
        <section
          className="flex h-[min(820px,calc(100vh-1.5rem))] w-full max-w-6xl overflow-hidden bg-[var(--color-surface)] shadow-[0_24px_80px_-32px_rgba(12,13,16,0.35)] animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <aside
            className="flex w-[252px] shrink-0 flex-col bg-[var(--color-surface-muted)] px-3 py-4"
            style={{ borderRight: "1px solid var(--color-hairline)" }}
          >
            <button
              type="button"
              onClick={onClose}
              className="mb-4 flex items-center gap-2 rounded-md px-3 py-2 text-left text-[13px] text-[var(--color-ink-muted)] transition-colors hover:bg-[var(--color-surface)] hover:text-[var(--color-ink)]"
            >
              <ArrowLeft size={15} />
              返回应用
            </button>
            <div className="space-y-1 overflow-auto">
              {items.map((item) => {
                const Icon = item.icon;
                const active = item.key === activeKey;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => onSelect(item.key)}
                    className={cn(
                      "flex w-full items-center gap-2.5 rounded-md px-3 py-2.5 text-left text-[13px] transition-colors",
                      active
                        ? "bg-[var(--color-surface)] text-[var(--color-ink)] shadow-[inset_0_0_0_1px_var(--color-hairline)]"
                        : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface)] hover:text-[var(--color-ink)]"
                    )}
                  >
                    <Icon size={15} />
                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>
          </aside>

          <main className="relative min-h-0 flex-1 overflow-hidden">
            <button
              type="button"
              onClick={onClose}
              className="absolute right-4 top-4 z-10 rounded-md p-2 text-[var(--color-ink-muted)] transition-colors hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
              aria-label="关闭设置"
            >
              <X size={16} />
            </button>
            <div className="h-full overflow-auto px-8 py-8 lg:px-12">
              {activeItem ? (
                <SettingsPanelContent
                  activeItem={activeItem}
                  navigationItems={navigationItems}
                  onOpenNavigationOrder={onOpenNavigationOrder}
                />
              ) : (
                <div className="flex h-full items-center justify-center text-[13px] text-[var(--color-ink-muted)]">
                  当前账号暂无可用设置项
                </div>
              )}
            </div>
          </main>
        </section>
      </div>
    </div>
  );
}

function SettingsPanelContent({
  activeItem,
  navigationItems,
  onOpenNavigationOrder,
}: {
  activeItem: SettingsPanelItem;
  navigationItems: NavigationItem[];
  onOpenNavigationOrder: () => void;
}) {
  if (activeItem.key === "navigation-order") {
    return (
      <div className="mx-auto max-w-3xl">
        <SettingsPageHeader item={activeItem} />
        <NavigationOrderPanel
          navigationItems={navigationItems}
          onOpenNavigationOrder={onOpenNavigationOrder}
        />
      </div>
    );
  }

  if (activeItem.href) {
    return (
      <div className="mx-auto max-w-3xl">
        <SettingsPageHeader item={activeItem} />
        <Link
          href={activeItem.href}
          className="inline-flex h-10 items-center gap-2 rounded-md bg-[var(--color-ink)] px-4 text-[13px] font-medium text-[var(--color-surface)] transition-opacity hover:opacity-90"
        >
          打开{activeItem.label}
          <ChevronRight size={15} />
        </Link>
      </div>
    );
  }

  return null;
}

function SettingsPageHeader({ item }: { item: SettingsPanelItem }) {
  const Icon = item.icon;
  return (
    <div className="mb-8">
      <div className="flex items-center gap-2.5">
        <Icon size={20} className="text-[var(--color-ink)]" />
        <h2 className="text-[28px] font-medium tracking-tight text-[var(--color-ink)]">
          {item.label}
        </h2>
      </div>
      <p className="mt-2 text-[13px] leading-6 text-[var(--color-ink-muted)]">
        {item.description}
      </p>
    </div>
  );
}

function NavigationOrderPanel({
  navigationItems,
  onOpenNavigationOrder,
}: {
  navigationItems: NavigationItem[];
  onOpenNavigationOrder: () => void;
}) {
  return (
    <div>
      <div className="rounded-lg border border-[var(--color-hairline)] bg-[var(--color-surface-muted)] p-4">
        {navigationItems.length > 0 ? (
          <ol className="grid gap-2 sm:grid-cols-2">
            {navigationItems.map((item, index) => (
              <li
                key={item.key}
                className="flex items-center gap-2 rounded-md bg-[var(--color-surface)] px-3 py-2 text-[12.5px] shadow-[inset_0_0_0_1px_var(--color-hairline)]"
              >
                <span className="w-5 text-right font-mono text-[11px] text-[var(--color-ink-faint)]">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span className="min-w-0 flex-1 truncate text-[var(--color-ink)]">{item.label}</span>
              </li>
            ))}
          </ol>
        ) : (
          <div className="rounded-md bg-[var(--color-surface)] px-4 py-8 text-center text-[12px] text-[var(--color-ink-faint)]">
            正在加载导航项
          </div>
        )}
      </div>
      <button type="button" onClick={onOpenNavigationOrder} className="btn-ink mt-4">
        <ArrowUpDown size={13} />
        调整顺序
      </button>
    </div>
  );
}
