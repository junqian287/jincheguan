"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  FileSearch,
  LayoutGrid,
  Settings,
  Shield,
  SlidersHorizontal,
  Tags,
  UserRound,
  Warehouse,
  type LucideIcon,
} from "lucide-react";
import AuditLogsPage from "@/features/admin/pages/AuditLogsPage";
import BusinessSettingsPage from "@/features/admin/pages/BusinessSettingsPage";
import SystemUsersPage from "@/features/admin/pages/SystemUsersPage";
import {
  hasPermission,
} from "@/features/admin";
import { WarehouseManagementPage } from "@/features/inventory/warehouses";
import { UserInfoSettingsPage } from "@/features/identity/pages";
import { useAuth } from "@/shared/auth";
import { cn } from "@/shared/lib/utils";
import { ProductLogo } from "@/shared/ui/ProductLogo";
import { useStockOutPlateHandlingPreference } from "@/features/sales/stock-out/lib/plateHandlingPreference";
import type { User } from "@/shared/auth/types/user";

type SettingsSectionKey =
  | "profile"
  | "general"
  | "business"
  | "warehouses"
  | "users"
  | "audit";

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
        description: "当前账号可见入口。",
        icon: Settings,
        content: (
          <GeneralSettingsPane
            user={user}
            userRole={user?.role ?? "未登录"}
          />
        ),
      },
      canManageBusinessSettings
        ? {
            key: "business",
            title: "经营参数",
            description: "库存预警、收支分类、付款方式、AI Key。",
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
    user,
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
      <ProductLogo alt="云车管" priority className="h-8 w-auto" />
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
  user,
  userRole,
}: {
  user: User | null;
  userRole: string;
}) {
  const [plateHandlingEnabled, setPlateHandlingEnabled] = useStockOutPlateHandlingPreference(user);

  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)]">
      <div className="flex-1 overflow-auto px-6 py-5 sm:px-10 sm:py-6 lg:px-14">
        <section className="max-w-5xl">
          <p className="mb-5 text-[13px] leading-6 text-[var(--color-ink-muted)]">
            当前角色 <span className="pill mx-1">{userRole}</span>
            决定设置分类和主导航入口的可见范围。
          </p>
          <div className="mb-5 card-flat p-6">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="flex items-start gap-3">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[var(--color-ink)] text-white">
                  <Tags size={15} />
                </span>
                <div>
                  <h3 className="text-[17px] font-medium tracking-tight">销售出库上牌方式</h3>
                  <p className="mt-1 max-w-2xl text-[13px] leading-6 text-[var(--color-ink-muted)]">
                    显示代办 / 自办选择。关闭后，销售出库明细不再显示上牌方式按钮，也不会要求录入上牌方式。
                  </p>
                </div>
              </div>
              <label className="inline-flex shrink-0 items-center gap-2 text-[13px] text-[var(--color-ink)]">
                <input
                  type="checkbox"
                  checked={plateHandlingEnabled}
                  onChange={(event) => setPlateHandlingEnabled(event.target.checked)}
                  className="h-4 w-4 accent-[var(--color-ink)]"
                />
                <span>{plateHandlingEnabled ? "已开启" : "已关闭"}</span>
              </label>
            </div>
          </div>

          <div className="card-flat p-6">
            <div className="flex items-start gap-3">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[var(--color-ink)] text-white">
                <LayoutGrid size={15} />
              </span>
              <div>
                <h3 className="text-[17px] font-medium tracking-tight">主导航入口</h3>
                <p className="mt-1 max-w-2xl text-[13px] leading-6 text-[var(--color-ink-muted)]">
                  左侧主导航按系统固定顺序展示；当前账号能看到哪些入口，由岗位权限决定。
                </p>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
