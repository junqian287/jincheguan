"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Menu } from "lucide-react";
import { usePathname } from "next/navigation";
import { useAuth } from "@/components/layout/AuthProvider";
import { Sidebar } from "@/components/layout/Sidebar";
import { PRICING_PATH } from "@/lib/auth/constants";
import { getRequiredPermissionForPath, hasPermission } from "@/lib/permissions";

function getTrialDaysRemaining(trialEndsAt: string | null | undefined) {
  if (!trialEndsAt) {
    return null;
  }
  const end = new Date(trialEndsAt).getTime();
  if (Number.isNaN(end)) {
    return null;
  }
  const remaining = end - Date.now();
  return Math.max(0, Math.ceil(remaining / (24 * 60 * 60 * 1000)));
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { user } = useAuth();
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const requiredPermission = getRequiredPermissionForPath(pathname);
  const canAccess = !requiredPermission || hasPermission(user, requiredPermission);
  const trialDaysRemaining = getTrialDaysRemaining(user?.trial_ends_at);

  useEffect(() => {
    setMobileSidebarOpen(false);
  }, [pathname]);

  return (
    <div className="flex h-screen bg-gray-50">
      <div className="hidden md:flex md:flex-shrink-0">
        <Sidebar />
      </div>

      <div className={`fixed inset-0 z-40 md:hidden ${mobileSidebarOpen ? "" : "pointer-events-none"}`}>
        <button
          type="button"
          aria-label="关闭导航菜单蒙层"
          onClick={() => setMobileSidebarOpen(false)}
          className={`absolute inset-0 bg-slate-900/35 transition-opacity ${mobileSidebarOpen ? "opacity-100" : "opacity-0"}`}
        />
        <div
          className={`absolute inset-y-0 left-0 transition-transform duration-200 ${mobileSidebarOpen ? "translate-x-0" : "-translate-x-full"}`}
        >
          <Sidebar mobile onNavigate={() => setMobileSidebarOpen(false)} onClose={() => setMobileSidebarOpen(false)} />
        </div>
      </div>

      <main className="min-w-0 flex-1 overflow-auto">
        {!mobileSidebarOpen ? (
          <button
            type="button"
            aria-label="打开导航菜单"
            onClick={() => setMobileSidebarOpen(true)}
            className="fixed bottom-20 left-4 z-30 inline-flex h-12 w-12 items-center justify-center rounded-full bg-gray-900 text-white shadow-lg transition hover:bg-black md:hidden"
          >
            <Menu size={20} />
          </button>
        ) : null}
        {canAccess ? (
          <div className="min-h-full">
            {trialDaysRemaining !== null ? (
              <div className="sticky top-0 z-20 border-b border-amber-200 bg-amber-50/95 px-4 py-3 backdrop-blur md:px-8">
                <div className="flex flex-col gap-2 text-sm text-amber-950 md:flex-row md:items-center md:justify-between">
                  <div className="font-medium">
                    {trialDaysRemaining > 0
                      ? `免费试用剩余 ${trialDaysRemaining} 天`
                      : "免费试用已结束，可继续联系开通正式套餐"}
                  </div>
                  <Link
                    href={PRICING_PATH}
                    className="inline-flex items-center gap-2 font-medium text-amber-800 transition hover:text-amber-900"
                  >
                    查看订阅方案
                  </Link>
                </div>
              </div>
            ) : null}
            {children}
          </div>
        ) : (
          <div className="flex h-full items-center justify-center bg-gray-50 px-8">
            <div className="rounded-2xl border border-amber-200 bg-white px-8 py-10 text-center">
              <div className="text-base font-semibold text-gray-900">当前角色无权访问该模块</div>
              <div className="mt-2 text-sm text-gray-500">
                请联系超级管理员调整账号角色，或切换到有对应权限的账号。
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
