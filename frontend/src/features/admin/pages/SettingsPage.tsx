"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import {
  ArrowRight,
  ArrowUpDown,
  FileSearch,
  LayoutGrid,
  Shield,
  SlidersHorizontal,
  Warehouse,
} from "lucide-react";
import {
  hasPermission,
  type NavigationItem,
  useNavigationItems,
  useUpdateNavigationItems,
} from "@/features/admin";
import { useAuth } from "@/shared/auth";
import { NavigationOrderDialog } from "@/shared/layout";

export default function SettingsPage() {
  const { user } = useAuth();
  const [dialogOpen, setDialogOpen] = useState(false);
  const { data: navigationItems = [] } = useNavigationItems();
  const updateNavigationMutation = useUpdateNavigationItems();
  const canManageBusinessSettings = hasPermission(user, "business_settings.manage");
  const canManageWarehouses = hasPermission(user, "warehouses.manage");
  const canManageUsers = hasPermission(user, "users.manage");
  const canViewAuditLogs = hasPermission(user, "audit.view");

  function handleSave(items: NavigationItem[]) {
    updateNavigationMutation.mutate(
      items.map((item, index) => ({ key: item.key, sort_order: index })),
      { onSuccess: () => setDialogOpen(false) }
    );
  }

  const adminCards = [
    canManageBusinessSettings
      ? {
          key: "business",
          eyebrow: "Operations",
          num: "01",
          title: "经营参数",
          desc: "维护默认库存预警值、经营收支分类和付款方式，前台单据会立即跟随。",
          href: "/settings/business",
          icon: <SlidersHorizontal size={14} />,
        }
      : null,
    canManageWarehouses
      ? {
          key: "warehouses",
          eyebrow: "Inventory",
          num: "02",
          title: "存货仓库",
          desc: "在库存模块下维护主仓库、分仓库和各地仓库资料。",
          href: "/stock/warehouses",
          icon: <Warehouse size={14} />,
        }
      : null,
    canManageUsers
      ? {
          key: "users",
          eyebrow: "People",
          num: "03",
          title: "公司账号",
          desc: "按岗位维护员工账号，控制谁能看到销售、财务、仓库和系统设置模块。",
          href: "/system-users",
          icon: <Shield size={14} />,
        }
      : null,
    canViewAuditLogs
      ? {
          key: "audit",
          eyebrow: "Compliance",
          num: "04",
          title: "操作审计",
          desc: "查看谁在什么时间操作了哪张单据、修改了哪些关键数据。",
          href: "/audit-logs",
          icon: <FileSearch size={14} />,
        }
      : null,
  ].filter(Boolean) as Array<{
    key: string;
    eyebrow: string;
    num: string;
    title: string;
    desc: string;
    href: string;
    icon: ReactNode;
  }>;

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header ---------------------------------------------- */}
      <header
        className="relative px-6 pt-10 pb-8 sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div className="mx-auto max-w-5xl">
          <p className="label-caps mb-3">Settings · 设置</p>
          <h1 className="text-4xl sm:text-5xl tracking-tight">设置中心</h1>
          <p
            className="mt-3 max-w-xl text-[13px] leading-relaxed"
            style={{ color: "var(--color-ink-muted)" }}
          >
            当前角色 <span className="pill mx-1">{user?.role ?? "未登录"}</span>
            将决定你可以看到哪些管理入口。所有员工均可调整个人导航顺序。
          </p>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-10 sm:px-10 lg:px-14">
        <div className="mx-auto max-w-5xl space-y-10">
          {/* Navigation order card --------------------------------- */}
          <section className="card-flat p-7 sm:p-8">
            <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <span
                    className="flex h-5 w-5 items-center justify-center rounded-sm"
                    style={{ backgroundColor: "var(--color-ink)", color: "hsl(0 0% 100%)" }}
                  >
                    <LayoutGrid size={12} />
                  </span>
                  <span className="label-caps">
                    <span className="font-mono mr-2">00</span>
                    Personal · 个人偏好
                  </span>
                </div>
                <h2 className="mt-3 text-[17px] font-medium tracking-tight">导航栏顺序</h2>
                <p className="mt-1 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  调整左侧导航栏模块的显示顺序，保存后立即生效。
                </p>
              </div>
              <button onClick={() => setDialogOpen(true)} className="btn-ink whitespace-nowrap">
                <ArrowUpDown size={13} />
                调整顺序
              </button>
            </div>

            {navigationItems.length > 0 ? (
              <ol className="mt-7 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {navigationItems.map((item, index) => (
                  <li
                    key={item.key}
                    className="flex items-center justify-between gap-3 rounded-md px-3 py-2.5"
                    style={{
                      backgroundColor: "var(--color-surface-muted)",
                      boxShadow: "inset 0 0 0 1px var(--color-hairline)",
                    }}
                  >
                    <span className="flex items-center gap-2.5 min-w-0">
                      <span
                        className="font-mono text-[11px] w-5 text-right"
                        style={{ color: "var(--color-ink-subtle)" }}
                      >
                        {String(index + 1).padStart(2, "0")}
                      </span>
                      <span className="truncate text-[13px]" style={{ color: "var(--color-ink)" }}>
                        {item.label}
                      </span>
                    </span>
                  </li>
                ))}
              </ol>
            ) : (
              <div
                className="mt-7 rounded-md px-4 py-6 text-center text-[12px]"
                style={{
                  backgroundColor: "var(--color-surface-muted)",
                  color: "var(--color-ink-subtle)",
                }}
              >
                暂无可调整的导航项
              </div>
            )}
          </section>

          {/* Admin sections -------------------------------------------- */}
          {adminCards.length > 0 ? (
            <div>
              <div className="mb-5 flex items-center gap-3">
                <span className="label-caps">Admin · 管理</span>
                <span
                  className="flex-1 divider-hair"
                  aria-hidden
                />
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                {adminCards.map((card) => (
                  <Link
                    key={card.key}
                    href={card.href}
                    className="card-flat group block p-6 transition-all duration-200 hover:shadow-sm"
                    style={{ transition: "box-shadow 220ms var(--ease-premium)" }}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span
                            className="flex h-5 w-5 items-center justify-center rounded-sm"
                            style={{
                              backgroundColor: "var(--color-surface-muted)",
                              color: "var(--color-ink-muted)",
                              boxShadow: "inset 0 0 0 1px var(--color-hairline)",
                            }}
                          >
                            {card.icon}
                          </span>
                          <span className="label-caps">
                            <span className="font-mono mr-2">{card.num}</span>
                            {card.eyebrow}
                          </span>
                        </div>
                        <h3 className="mt-3 text-[16px] font-medium tracking-tight">
                          {card.title}
                        </h3>
                        <p
                          className="mt-1.5 text-[13px] leading-relaxed"
                          style={{ color: "var(--color-ink-muted)" }}
                        >
                          {card.desc}
                        </p>
                      </div>
                      <ArrowRight
                        size={14}
                        className="mt-1 shrink-0 transition-transform duration-200 group-hover:translate-x-0.5"
                        style={{ color: "var(--color-ink-subtle)" }}
                      />
                    </div>
                  </Link>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </div>

      <NavigationOrderDialog
        open={dialogOpen}
        items={navigationItems}
        isSaving={updateNavigationMutation.isPending}
        onClose={() => setDialogOpen(false)}
        onSave={handleSave}
      />
    </div>
  );
}
