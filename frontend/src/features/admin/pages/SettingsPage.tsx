"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ArrowDown,
  ArrowUp,
  Building2,
  FileSearch,
  GripVertical,
  LayoutGrid,
  Loader2,
  Settings,
  Shield,
  SlidersHorizontal,
  UserRound,
  Warehouse,
  type LucideIcon,
} from "lucide-react";
import AuditLogsPage from "@/features/admin/pages/AuditLogsPage";
import BusinessSettingsPage from "@/features/admin/pages/BusinessSettingsPage";
import { PlatformCompaniesPage } from "@/features/admin/pages/PlatformCompaniesPage";
import SystemUsersPage from "@/features/admin/pages/SystemUsersPage";
import {
  hasPermission,
  type NavigationItem,
  useNavigationItems,
  useUpdateNavigationItems,
} from "@/features/admin";
import { WarehouseManagementPage } from "@/features/inventory/warehouses";
import { UserInfoSettingsPage } from "@/features/identity/pages";
import { useAuth } from "@/shared/auth";
import { cn } from "@/shared/lib/utils";

type SettingsSectionKey =
  | "profile"
  | "general"
  | "business"
  | "warehouses"
  | "users"
  | "audit"
  | "platform";

interface SettingsSection {
  key: SettingsSectionKey;
  title: string;
  description: string;
  icon: LucideIcon;
  content: ReactNode;
}

export default function SettingsPage({
  initialSection = "general",
}: {
  initialSection?: SettingsSectionKey;
} = {}) {
  const { user } = useAuth();
  const { data: navigationItems = [] } = useNavigationItems();
  const updateNavigationMutation = useUpdateNavigationItems();
  const [activeKey, setActiveKey] = useState<SettingsSectionKey>(initialSection);

  const canManageBusinessSettings = hasPermission(user, "business_settings.manage");
  const canManageWarehouses = hasPermission(user, "warehouses.manage");
  const canManageUsers = hasPermission(user, "users.manage");
  const canViewAuditLogs = hasPermission(user, "audit.view");

  const sections = useMemo(() => {
    const items: Array<SettingsSection | null> = [
      {
        key: "profile",
        title: "用户信息",
        description: "头像和当前账号资料。",
        icon: UserRound,
        content: <UserInfoSettingsPage />,
      },
      {
        key: "general",
        title: "常规",
        description: "导航顺序和当前账号可见入口。",
        icon: Settings,
        content: (
          <GeneralSettingsPane
            userRole={user?.role ?? "未登录"}
            navigationItems={navigationItems}
            isSaving={updateNavigationMutation.isPending}
            onSave={(items) =>
              updateNavigationMutation.mutate(
                items.map((item, index) => ({ key: item.key, sort_order: index }))
              )
            }
          />
        ),
      },
      canManageBusinessSettings
        ? {
            key: "business",
            title: "经营参数",
            description: "库存预警、收支分类、付款方式。",
            icon: SlidersHorizontal,
            content: <BusinessSettingsPage embedded />,
          }
        : null,
      canManageWarehouses
        ? {
            key: "warehouses",
            title: "存货仓库",
            description: "主仓库、分仓库、业务仓库。",
            icon: Warehouse,
            content: <WarehouseManagementPage embedded />,
          }
        : null,
      canManageUsers
        ? {
            key: "users",
            title: "公司账号",
            description: "员工账号、岗位权限、密码重置。",
            icon: Shield,
            content: <SystemUsersPage embedded />,
          }
        : null,
      user?.is_platform_admin
        ? {
            key: "platform",
            title: "平台开户",
            description: "客户公司开通、试用和停用。",
            icon: Building2,
            content: <PlatformCompaniesPage embedded />,
          }
        : null,
      canViewAuditLogs
        ? {
            key: "audit",
            title: "操作审计",
            description: "操作记录和关键数据变更。",
            icon: FileSearch,
            content: <AuditLogsPage embedded />,
          }
        : null,
    ];
    return items.filter((item): item is SettingsSection => item != null);
  }, [
    canManageBusinessSettings,
    canManageUsers,
    canManageWarehouses,
    canViewAuditLogs,
    navigationItems,
    updateNavigationMutation,
    user?.is_platform_admin,
    user?.role,
  ]);

  useEffect(() => {
    if (sections.some((section) => section.key === activeKey)) return;
    setActiveKey(sections[0]?.key ?? "general");
  }, [activeKey, sections]);

  const activeSection = sections.find((section) => section.key === activeKey) ?? sections[0];

  return (
    <div className="flex h-full min-h-0 overflow-hidden bg-[var(--color-canvas)]">
      <aside className="hidden w-[260px] shrink-0 flex-col border-r border-[var(--color-hairline)] bg-[var(--color-surface-muted)] px-4 py-4 md:flex">
        <div className="px-2 pb-5 pt-1">
          <ProductLogoLink />
        </div>

        <nav aria-label="设置分类" className="min-h-0 flex-1 space-y-1.5 overflow-auto px-1">
          {sections.map((section) => (
            <SettingsNavButton
              key={section.key}
              section={section}
              active={section.key === activeSection?.key}
              onClick={() => setActiveKey(section.key)}
            />
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <div className="border-b border-[var(--color-hairline)] bg-[var(--color-surface)] px-4 py-3 md:hidden">
          <div className="mb-3">
            <ProductLogoLink />
          </div>
          <div className="flex gap-2 overflow-x-auto pb-1">
            {sections.map((section) => {
              const Icon = section.icon;
              const active = section.key === activeSection?.key;
              return (
                <button
                  key={section.key}
                  type="button"
                  onClick={() => setActiveKey(section.key)}
                  className={cn(
                    "inline-flex h-9 shrink-0 items-center gap-2 rounded-md px-3 text-[13px] font-medium transition-colors",
                    active
                      ? "bg-[var(--color-ink)] text-white"
                      : "bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]"
                  )}
                >
                  <Icon size={14} />
                  {section.title}
                </button>
              );
            })}
          </div>
        </div>

        <main className="min-h-0 flex-1 overflow-hidden">
          {activeSection ? (
            activeSection.content
          ) : (
            <div className="flex h-full items-center justify-center text-[13px] text-[var(--color-ink-muted)]">
              当前账号暂无可用设置项
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

function ProductLogoLink() {
  return (
    <Link
      href="/dashboard"
      aria-label="返回应用"
      className="inline-flex w-fit items-center rounded-md transition-opacity hover:opacity-80"
    >
      <Image
        src="/brand/comebike-logo.svg"
        alt="ComeBike"
        width={152}
        height={32}
        priority
        className="h-8 w-auto"
      />
    </Link>
  );
}

function SettingsNavButton({
  section,
  active,
  onClick,
}: {
  section: SettingsSection;
  active: boolean;
  onClick: () => void;
}) {
  const Icon = section.icon;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex h-11 w-full items-center gap-3 rounded-md px-3.5 text-left transition-colors",
        active
          ? "bg-[var(--color-surface)] text-[var(--color-ink)] shadow-[inset_0_0_0_1px_var(--color-hairline)]"
          : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface)] hover:text-[var(--color-ink)]"
      )}
    >
      <span className="flex h-5 w-5 shrink-0 items-center justify-center">
        <Icon size={16} />
      </span>
      <span className="min-w-0 truncate text-[14px] font-medium">
        {section.title}
      </span>
    </button>
  );
}

function GeneralSettingsPane({
  userRole,
  navigationItems,
  isSaving,
  onSave,
}: {
  userRole: string;
  navigationItems: NavigationItem[];
  isSaving: boolean;
  onSave: (items: NavigationItem[]) => void;
}) {
  const [draftItems, setDraftItems] = useState(navigationItems);

  useEffect(() => {
    setDraftItems(navigationItems);
  }, [navigationItems]);

  function moveItem(index: number, direction: -1 | 1) {
    const nextIndex = index + direction;
    if (nextIndex < 0 || nextIndex >= draftItems.length) return;
    const next = [...draftItems];
    [next[index], next[nextIndex]] = [next[nextIndex], next[index]];
    setDraftItems(next.map((item, sort_order) => ({ ...item, sort_order })));
  }

  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)]">
      <header className="border-b border-[var(--color-hairline)] px-6 pb-6 pt-8 sm:px-10 lg:px-14">
        <h2 className="text-[28px] font-medium tracking-tight text-[var(--color-ink)]">常规</h2>
        <p className="mt-2 max-w-2xl text-[13px] leading-6 text-[var(--color-ink-muted)]">
          当前角色 <span className="pill mx-1">{userRole}</span>
          决定设置分类和主导航入口的可见范围。
        </p>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <section className="max-w-5xl">
          <div className="card-flat p-6">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <span className="flex h-8 w-8 items-center justify-center rounded-md bg-[var(--color-ink)] text-white">
                    <LayoutGrid size={15} />
                  </span>
                  <div>
                    <h3 className="text-[17px] font-medium tracking-tight">导航栏顺序</h3>
                    <p className="mt-1 text-[12px] text-[var(--color-ink-muted)]">
                      左侧主导航模块显示顺序。
                    </p>
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => onSave(draftItems.map((item, index) => ({ ...item, sort_order: index })))}
                disabled={isSaving || draftItems.length === 0}
                className="btn-ink disabled:opacity-60"
              >
                {isSaving ? <Loader2 size={14} className="animate-spin" /> : null}
                保存顺序
              </button>
            </div>

            <div className="mt-6 grid gap-3 lg:grid-cols-2">
              {draftItems.length > 0 ? (
                draftItems.map((item, index) => (
                  <div
                    key={item.key}
                    className="flex items-center gap-3 rounded-md border border-[var(--color-hairline)] bg-[var(--color-surface-muted)] px-4 py-3"
                  >
                    <GripVertical size={14} className="shrink-0 text-[var(--color-ink-faint)]" />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[13px] font-medium text-[var(--color-ink)]">
                        {item.label}
                      </div>
                      <div className="mt-1 font-mono text-[11px] tabular-nums text-[var(--color-ink-faint)]">
                        当前第 {String(index + 1).padStart(2, "0")} 位
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <OrderMoveButton
                        label="上移"
                        disabled={isSaving || index === 0}
                        onClick={() => moveItem(index, -1)}
                      >
                        <ArrowUp size={13} />
                      </OrderMoveButton>
                      <OrderMoveButton
                        label="下移"
                        disabled={isSaving || index === draftItems.length - 1}
                        onClick={() => moveItem(index, 1)}
                      >
                        <ArrowDown size={13} />
                      </OrderMoveButton>
                    </div>
                  </div>
                ))
              ) : (
                <div className="rounded-md bg-[var(--color-surface-muted)] px-4 py-12 text-center text-[12px] text-[var(--color-ink-faint)] lg:col-span-2">
                  正在加载导航项
                </div>
              )}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}

function OrderMoveButton({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string;
  disabled: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      className="flex h-8 w-8 items-center justify-center rounded-md border border-[var(--color-hairline)] bg-[var(--color-surface)] text-[var(--color-ink)] transition-colors hover:bg-[var(--color-surface-muted)] disabled:cursor-not-allowed disabled:opacity-40"
    >
      {children}
    </button>
  );
}
