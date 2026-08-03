"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { useAuth } from "@/shared/auth";
import { cn } from "@/shared/lib/utils";
import { getVisibleMobileTabs } from "@/features/mobile-app/lib/navigation";
import { MaterialSymbol } from "@/features/mobile-app/components/MobileUi";

const FULLSCREEN_MOBILE_APP_PATHS = ["/mobile-app/purchase/stock-in"];

const ROUTE_TITLES: Array<{ prefix: string; title: string; subtitle?: string }> = [
  { prefix: "/mobile-app/sales/stock-out", title: "销售出库", subtitle: "零售整车" },
  { prefix: "/mobile-app/vehicle-status", title: "车辆状态", subtitle: "交付进度" },
  { prefix: "/mobile-app/settings/users", title: "员工账号", subtitle: "角色与权限" },
  { prefix: "/mobile-app/settings/warehouses", title: "仓库管理" },
  { prefix: "/mobile-app/settings/audit", title: "操作审计" },
  { prefix: "/mobile-app/settings", title: "经营设置" },
  { prefix: "/mobile-app/search", title: "全局搜索" },
  { prefix: "/mobile-app/catalog", title: "商品档案" },
  { prefix: "/mobile-app/counterparties", title: "往来对象" },
  { prefix: "/mobile-app/finance/accounts", title: "资金账户" },
  { prefix: "/mobile-app/finance/records", title: "经营收支" },
  { prefix: "/mobile-app/purchase/orders", title: "采购下单" },
  { prefix: "/mobile-app/purchase/after-sales", title: "采购退换" },
  { prefix: "/mobile-app/sales/after-sales", title: "销售退换" },
  { prefix: "/mobile-app/sales/wholesale", title: "批发业务" },
  { prefix: "/mobile-app/inspection", title: "验车上牌" },
  { prefix: "/mobile-app/assistant", title: "AI 助手" },
  { prefix: "/mobile-app/reports", title: "经营报表" },
  { prefix: "/mobile-app/inventory/stock", title: "库存车辆" },
];

const TOP_LEVEL_PATHS = new Set([
  "/mobile-app",
  "/mobile-app/inventory/stock",
  "/mobile-app/reports",
]);

const TAB_SYMBOLS: Record<string, string> = {
  home: "home",
  business: "business_center",
  stock: "inventory_2",
  reports: "analytics",
  mine: "person",
};

type CapacitorListener = { remove: () => Promise<void> | void };
type CapacitorAppPlugin = {
  addListener?: (
    event: "backButton",
    listener: (event: { canGoBack?: boolean }) => void
  ) => Promise<CapacitorListener> | CapacitorListener;
  minimizeApp?: () => Promise<void>;
};

declare global {
  interface Window {
    Capacitor?: {
      isNativePlatform?: () => boolean;
      Plugins?: {
        App?: CapacitorAppPlugin;
      };
    };
  }
}

export function MobileAppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user } = useAuth();
  const [online, setOnline] = useState(true);
  const tabs = useMemo(() => getVisibleMobileTabs(user), [user]);
  const requestedTab = searchParams.get("tab") || "home";
  const activeTab = tabs.some((item) => item.key === requestedTab) ? requestedTab : "home";
  const fullscreen = FULLSCREEN_MOBILE_APP_PATHS.some((path) => pathname.startsWith(path));
  const topLevel = TOP_LEVEL_PATHS.has(pathname);
  const rootTabTitle =
    activeTab === "business"
      ? "业务中心"
      : activeTab === "reports"
        ? "经营报表"
        : activeTab === "mine"
          ? "我的"
          : "云车管";
  const routeMeta = ROUTE_TITLES.find(
    (item) => pathname === item.prefix || pathname.startsWith(`${item.prefix}/`)
  );
  const title = pathname === "/mobile-app" ? rootTabTitle : routeMeta?.title || "云车管";
  const subtitle =
    pathname === "/mobile-app"
      ? activeTab === "home"
        ? user?.company_name || "门店经营"
        : user?.company_name || undefined
      : routeMeta?.subtitle;

  useEffect(() => {
    setOnline(window.navigator.onLine);
    const handleOnline = () => setOnline(true);
    const handleOffline = () => setOnline(false);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, []);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  useEffect(() => {
    const appPlugin = window.Capacitor?.Plugins?.App;
    if (!window.Capacitor?.isNativePlatform?.() || !appPlugin?.addListener) return undefined;

    let listener: CapacitorListener | undefined;
    const pendingListener = appPlugin.addListener("backButton", () => {
        if (!topLevel) {
          router.back();
          return;
        }
        void appPlugin.minimizeApp?.();
      });
    void Promise.resolve(pendingListener)
      .then((handle) => {
        listener = handle;
      });

    return () => {
      void listener?.remove();
    };
  }, [router, topLevel]);

  if (fullscreen) {
    return <div className="jcg-mobile-app min-h-dvh bg-[#f7f8fb] text-[#172033]">{children}</div>;
  }

  return (
    <div className="jcg-mobile-app">
      <div className="mobile-app-viewport mx-auto min-h-dvh w-full max-w-[480px] bg-[#f7f8fb]">
        <header className="sticky top-0 z-30 border-b border-[#e7eaf0] bg-white/95 px-4 pb-3 pt-[max(12px,env(safe-area-inset-top))] backdrop-blur-xl">
          <div className="flex min-h-11 items-center gap-3">
            {!topLevel ? (
              <button
                type="button"
                onClick={() => router.back()}
                className="grid h-10 w-10 shrink-0 place-items-center rounded-full text-[#344054] transition hover:bg-[#f1f4f8]"
                aria-label="返回上一页"
              >
                <MaterialSymbol name="arrow_back" size={22} />
              </button>
            ) : null}
            <div className="min-w-0 flex-1">
              <div className="truncate text-[17px] font-semibold tracking-[-0.02em] text-[#172033]">
                {title}
              </div>
              {subtitle ? (
                <div className="mt-0.5 truncate text-[11px] text-[#7a8394]">{subtitle}</div>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="grid h-10 w-10 shrink-0 place-items-center rounded-full text-[#596579] transition hover:bg-[#f1f4f8]"
              aria-label="刷新当前页面"
            >
              <MaterialSymbol name="refresh" size={21} />
            </button>
          </div>
        </header>

        {!online ? (
          <div
            role="status"
            className="sticky top-[68px] z-20 flex items-center justify-center gap-2 border-b border-[#f2d3ab] bg-[#fff8eb] px-4 py-2 text-[12px] text-[#8b5d1b]"
          >
            <MaterialSymbol name="cloud_off" size={17} />
            当前网络不可用，查询和提交会在恢复网络后重试
          </div>
        ) : null}

        <main className="min-h-[calc(100dvh-142px)] px-4 pb-[calc(92px+env(safe-area-inset-bottom))] pt-4">
          {children}
        </main>

        <nav className="fixed inset-x-0 bottom-0 z-30 mx-auto max-w-[480px] border-t border-[#e4e8ef] bg-white/97 pb-[max(6px,env(safe-area-inset-bottom))] pt-1 backdrop-blur-xl">
          <div
            className="grid px-2"
            style={{ gridTemplateColumns: `repeat(${Math.max(tabs.length, 1)}, minmax(0, 1fr))` }}
          >
            {tabs.map((item) => {
              const selected =
                item.key === "home"
                  ? pathname === "/mobile-app" && activeTab === "home"
                  : item.key === "stock"
                    ? pathname === "/mobile-app/inventory/stock"
                    : item.key === "reports"
                      ? pathname === "/mobile-app/reports" ||
                        (pathname === "/mobile-app" && activeTab === "reports")
                      : pathname === "/mobile-app" && activeTab === item.key;

              return (
                <Link
                  key={item.key}
                  href={item.href}
                  aria-current={selected ? "page" : undefined}
                  className={cn(
                    "relative flex min-h-[58px] flex-col items-center justify-center gap-1 rounded-[12px] text-[10px] font-medium transition",
                    selected ? "text-[#244f8f]" : "text-[#7a8394]"
                  )}
                >
                  <span
                    className={cn(
                      "grid h-7 min-w-11 place-items-center rounded-full px-3 transition",
                      selected && "bg-[#e9f0fb]"
                    )}
                  >
                    <MaterialSymbol
                      name={TAB_SYMBOLS[item.key] || "circle"}
                      size={20}
                      filled={selected}
                    />
                  </span>
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>
        </nav>
      </div>
    </div>
  );
}
