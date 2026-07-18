"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Menu, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useAuth } from "@/shared/auth";
import { cn } from "@/shared/lib/utils";
import {
  getVisibleMobileModules,
  MOBILE_TABS,
} from "@/features/mobile-app/lib/navigation";

const FULLSCREEN_MOBILE_APP_PATHS = ["/mobile-app/purchase/stock-in"];

export function MobileAppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { user } = useAuth();
  const [moduleSheetOpen, setModuleSheetOpen] = useState(false);
  const visibleModules = useMemo(() => getVisibleMobileModules(user), [user]);
  const activeTab = searchParams.get("tab") || "home";
  const fullscreen = FULLSCREEN_MOBILE_APP_PATHS.some((path) => pathname.startsWith(path));

  if (fullscreen) {
    return <div className="min-h-dvh bg-[#f6f7f9] text-[#111827]">{children}</div>;
  }

  return (
    <div className="min-h-dvh bg-[#f6f7f9] text-[#111827]">
      <header className="sticky top-0 z-30 border-b border-[#e5e7eb] bg-white/95 px-4 pb-3 pt-[calc(env(safe-area-inset-top)+12px)] backdrop-blur">
        <div className="mx-auto flex max-w-[720px] items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[12px] text-[#64748b]">金车管移动客户端</div>
            <div className="truncate text-[17px] font-semibold">{user?.company_name || "门店经营"}</div>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/mobile-app/search"
              className="grid h-10 w-10 place-items-center rounded-full border border-[#d1d5db] bg-white text-[#1f2937]"
              aria-label="搜索"
            >
              <Search size={18} />
            </Link>
            <button
              type="button"
              className="grid h-10 w-10 place-items-center rounded-full border border-[#d1d5db] bg-white text-[#1f2937]"
              aria-label="打开业务模块"
              onClick={() => setModuleSheetOpen(true)}
            >
              <Menu size={18} />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto min-h-[calc(100dvh-140px)] w-full max-w-[720px] px-4 pb-28 pt-4">
        {children}
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-[#e5e7eb] bg-white pb-[calc(env(safe-area-inset-bottom)+6px)] pt-1">
        <div className="mx-auto grid max-w-[720px] grid-cols-5 px-2">
          {MOBILE_TABS.map((item) => {
            const Icon = item.icon;
            const selected =
              item.key === "home"
                ? pathname === "/mobile-app" && activeTab === "home"
                : item.key === "stock"
                  ? pathname === "/mobile-app/catalog" || pathname.startsWith("/mobile-app/inventory")
                  : activeTab === item.key;

            return (
              <Link
                key={item.key}
                href={item.href}
                className={cn(
                  "flex min-h-[54px] flex-col items-center justify-center gap-1 rounded-md text-[11px]",
                  selected ? "text-[#111827]" : "text-[#64748b]"
                )}
              >
                <Icon size={20} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>

      {moduleSheetOpen ? (
        <div
          className="fixed inset-0 z-40 bg-black/30"
          onClick={() => setModuleSheetOpen(false)}
          role="presentation"
        >
          <div
            className="absolute inset-x-0 bottom-0 max-h-[78dvh] overflow-y-auto rounded-t-2xl bg-white p-4 pb-[calc(env(safe-area-inset-bottom)+20px)]"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-label="业务模块"
          >
            <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-[#d1d5db]" />
            <h2 className="mb-4 text-[17px] font-semibold">业务模块</h2>
            <div className="space-y-5">
              {visibleModules.map((group) => (
                <section key={group.key}>
                  <div className="mb-2 text-[12px] font-medium text-[#64748b]">{group.label}</div>
                  <div className="grid grid-cols-3 gap-2">
                    {group.items.map((item) => {
                      const Icon = item.icon;
                      return (
                        <Link
                          key={item.key}
                          href={item.href}
                          onClick={() => setModuleSheetOpen(false)}
                          className="flex min-h-[76px] flex-col items-center justify-center gap-2 rounded-lg border border-[#e5e7eb] bg-[#f9fafb] text-center text-[12px] font-medium text-[#1f2937]"
                        >
                          <Icon size={20} />
                          <span>{item.label}</span>
                        </Link>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
