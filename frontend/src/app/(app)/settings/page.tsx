"use client";

import Link from "next/link";
import { useState } from "react";
import {
  ArrowUpDown,
  FileSearch,
  Settings as SettingsIcon,
  Shield,
  SlidersHorizontal,
  Warehouse,
} from "lucide-react";
import { useAuth } from "@/components/layout/AuthProvider";
import { NavigationOrderDialog } from "@/components/layout/NavigationOrderDialog";
import { useNavigationItems, useUpdateNavigationItems } from "@/lib/hooks/useNavigation";
import { hasPermission } from "@/lib/permissions";
import type { NavigationItem } from "@/types/navigation";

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

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <h1 className="text-sm font-semibold text-gray-900">设置</h1>
      </header>

      <div className="flex-1 overflow-auto px-8 py-5">
        <section className="mb-5 max-w-3xl rounded-2xl border border-blue-100 bg-blue-50/60 p-6">
          <div className="text-xs font-medium uppercase tracking-[0.18em] text-blue-600">当前账号</div>
          <div className="mt-2 text-xl font-semibold text-gray-900">{user?.role ?? "未登录"}</div>
          <p className="mt-2 text-sm text-gray-600">
            设置中心现在会按角色自动裁剪入口。所有员工都能调整自己的导航顺序，管理类入口只对有权限的岗位显示。
          </p>
        </section>

        <section className="max-w-3xl rounded-2xl border border-gray-100 bg-white p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-4">
              <div className="rounded-2xl bg-blue-50 p-3 text-blue-600">
                <SettingsIcon size={20} />
              </div>
              <div>
                <h2 className="text-base font-semibold text-gray-900">导航栏顺序</h2>
                <p className="mt-1 text-sm text-gray-500">
                  调整左侧导航栏模块的显示顺序，保存后会立即生效。
                </p>
              </div>
            </div>
            <button
              onClick={() => setDialogOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
            >
              <ArrowUpDown size={15} />
              调整顺序
            </button>
          </div>

          <div className="mt-6 grid gap-3 md:grid-cols-2">
            {navigationItems.map((item, index) => (
              <div
                key={item.key}
                className="rounded-xl border border-gray-200 bg-gray-50/70 px-4 py-3"
              >
                <div className="text-sm font-medium text-gray-900">{item.label}</div>
                <div className="mt-1 text-xs text-gray-400">当前第 {index + 1} 位</div>
              </div>
            ))}
          </div>
        </section>

        {canManageBusinessSettings ? (
          <section className="mt-5 max-w-3xl rounded-2xl border border-gray-100 bg-white p-6">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-start gap-4">
                <div className="rounded-2xl bg-violet-50 p-3 text-violet-600">
                  <SlidersHorizontal size={20} />
                </div>
                <div>
                  <h2 className="text-base font-semibold text-gray-900">经营参数</h2>
                  <p className="mt-1 text-sm text-gray-500">
                    维护默认库存预警值、经营收支分类和付款方式，前台单据会立即跟随。
                  </p>
                </div>
              </div>
              <Link
                href="/settings/business"
                className="inline-flex items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
              >
                进入管理
              </Link>
            </div>
          </section>
        ) : null}

        {canManageWarehouses ? (
          <section className="mt-5 max-w-3xl rounded-2xl border border-gray-100 bg-white p-6">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-start gap-4">
                <div className="rounded-2xl bg-emerald-50 p-3 text-emerald-600">
                  <Warehouse size={20} />
                </div>
                <div>
                  <h2 className="text-base font-semibold text-gray-900">存货仓库</h2>
                  <p className="mt-1 text-sm text-gray-500">
                    在库存模块下维护主仓库、分仓库和各地仓库资料。
                  </p>
                </div>
              </div>
              <Link
                href="/stock/warehouses"
                className="inline-flex items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
              >
                进入管理
              </Link>
            </div>
          </section>
        ) : null}

        {canManageUsers ? (
          <section className="mt-5 max-w-3xl rounded-2xl border border-gray-100 bg-white p-6">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-start gap-4">
                <div className="rounded-2xl bg-sky-50 p-3 text-sky-600">
                  <Shield size={20} />
                </div>
                <div>
                  <h2 className="text-base font-semibold text-gray-900">公司账号</h2>
                  <p className="mt-1 text-sm text-gray-500">
                    按岗位维护员工账号，控制谁能看到销售、财务、仓库和系统设置模块。
                  </p>
                </div>
              </div>
              <Link
                href="/system-users"
                className="inline-flex items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
              >
                进入管理
              </Link>
            </div>
          </section>
        ) : null}

        {canViewAuditLogs ? (
          <section className="mt-5 max-w-3xl rounded-2xl border border-gray-100 bg-white p-6">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-start gap-4">
                <div className="rounded-2xl bg-amber-50 p-3 text-amber-600">
                  <FileSearch size={20} />
                </div>
                <div>
                  <h2 className="text-base font-semibold text-gray-900">操作审计</h2>
                  <p className="mt-1 text-sm text-gray-500">
                    查看谁在什么时间操作了哪张单据、修改了哪些关键数据。
                  </p>
                </div>
              </div>
              <Link
                href="/audit-logs"
                className="inline-flex items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
              >
                查看日志
              </Link>
            </div>
          </section>
        ) : null}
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
