"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ArrowRight,
  ArrowUpDown,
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
  action?: "navigation-order";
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
          action: "navigation-order" as const,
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
      <div className="border-t border-[color:var(--color-sidebar-hairline)] px-3 py-3">
        <div className="flex items-center justify-between gap-3 px-1">
          <span className="label-caps-sidebar">设置</span>
          <button
            type="button"
            onClick={openSettingsPanel}
            className="flex h-9 w-9 items-center justify-center rounded-md bg-[var(--color-sidebar-active)] text-[var(--color-sidebar-ink-muted)] shadow-[inset_0_0_0_1px_var(--color-sidebar-hairline)] transition-colors duration-[var(--duration-fast)] hover:bg-[var(--color-sidebar-hover)] hover:text-[var(--color-sidebar-ink)]"
            aria-label="打开设置"
            title="设置"
          >
            <Settings size={16} />
          </button>
        </div>
      </div>

      {settingsOpen ? (
        <SettingsPanelDialog
          items={settingsItems}
          activeItem={activeSettingsItem}
          activeKey={activeSettingsKey}
          navigationItems={navigationItems ?? []}
          onSelect={setActiveSettingsKey}
          onClose={() => setSettingsOpen(false)}
          onNavigate={onNavigate}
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
  onNavigate,
  onOpenNavigationOrder,
}: {
  items: SettingsPanelItem[];
  activeItem: SettingsPanelItem | null;
  activeKey: string;
  navigationItems: NavigationItem[];
  onSelect: (key: string) => void;
  onClose: () => void;
  onNavigate?: () => void;
  onOpenNavigationOrder: () => void;
}) {
  const ActiveIcon = activeItem?.icon ?? Settings;

  return (
    <div className="fixed inset-0 z-40 overflow-y-auto px-4 py-6 animate-fade-in">
      <button
        type="button"
        aria-label="关闭设置面板蒙层"
        className="absolute inset-0 cursor-default backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.42)" }}
        onClick={onClose}
      />
      <div className="relative flex min-h-full items-center justify-center">
        <section
          className="card-editorial flex h-[min(700px,calc(100vh-3rem))] w-full max-w-4xl flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <header
            className="flex items-center justify-between px-5 py-4"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div className="flex items-center gap-2.5">
              <span
                className="flex h-8 w-8 items-center justify-center rounded-md"
                style={{
                  backgroundColor: "var(--color-ink)",
                  color: "white",
                }}
              >
                <Settings size={15} />
              </span>
              <div>
                <h2 className="text-[17px] font-medium tracking-tight">设置</h2>
                <p className="mt-0.5 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                  账号、经营参数与系统入口
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="btn-ghost p-2"
              aria-label="关闭设置"
            >
              <X size={16} />
            </button>
          </header>

          <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-[220px_1fr]">
            <aside
              className="space-y-1 overflow-auto border-b border-[var(--color-hairline)] bg-[var(--color-surface-muted)] px-3 py-4 md:border-b-0 md:border-r"
              style={{ borderColor: "var(--color-hairline)" }}
            >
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
            </aside>

            <main className="min-h-0 overflow-auto px-6 py-6">
              {activeItem ? (
                <div className="mx-auto max-w-xl">
                  <div className="flex items-start gap-3">
                    <span
                      className="flex h-10 w-10 items-center justify-center rounded-md"
                      style={{
                        backgroundColor: "var(--color-surface-muted)",
                        color: "var(--color-ink-muted)",
                        boxShadow: "inset 0 0 0 1px var(--color-hairline)",
                      }}
                    >
                      <ActiveIcon size={17} />
                    </span>
                    <div className="min-w-0">
                      <h3 className="text-[20px] font-medium tracking-tight">{activeItem.label}</h3>
                      <p className="mt-1 text-[13px] leading-6" style={{ color: "var(--color-ink-muted)" }}>
                        {activeItem.description}
                      </p>
                    </div>
                  </div>

                  <div className="mt-6">
                    {activeItem.action === "navigation-order" ? (
                      <NavigationOrderPanel
                        navigationItems={navigationItems}
                        onOpenNavigationOrder={onOpenNavigationOrder}
                      />
                    ) : activeItem.href ? (
                      <SettingsLinkPanel
                        href={activeItem.href}
                        label={activeItem.label}
                        onClose={onClose}
                        onNavigate={onNavigate}
                      />
                    ) : null}
                  </div>
                </div>
              ) : (
                <div className="flex h-full items-center justify-center text-[13px] text-[var(--color-ink-muted)]">
                  当前账号暂无可用设置项
                </div>
              )}
            </main>
          </div>
        </section>
      </div>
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

function SettingsLinkPanel({
  href,
  label,
  onClose,
  onNavigate,
}: {
  href: string;
  label: string;
  onClose: () => void;
  onNavigate?: () => void;
}) {
  function handleClick() {
    onClose();
    onNavigate?.();
  }

  return (
    <Link href={href} onClick={handleClick} className="btn-ink inline-flex">
      进入{label}
      <ArrowRight size={13} />
    </Link>
  );
}
