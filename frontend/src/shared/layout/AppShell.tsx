"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Menu, Lock } from "lucide-react";
import { usePathname, useSearchParams } from "next/navigation";
import { useAuth } from "@/shared/auth";
import { Sidebar, WorkspaceTabs } from "@/shared/layout";
import { PRICING_PATH } from "@/shared/auth";
import { canAccessPath } from "@/shared/auth/permissions";

const SCROLL_STATE_PREFIX = "comebike.pageScroll.v1";

function getTrialDaysRemaining(trialEndsAt: string | null | undefined) {
  if (!trialEndsAt) return null;
  const end = new Date(trialEndsAt).getTime();
  if (Number.isNaN(end)) return null;
  const remaining = end - Date.now();
  return Math.max(0, Math.ceil(remaining / (24 * 60 * 60 * 1000)));
}

function isCompanyAccessBlocked(user: ReturnType<typeof useAuth>["user"]) {
  const access = user?.company_access;
  if (!access || user?.is_platform_admin) return false;
  if (access.status === "停用") return true;
  if (access.status === "试用") {
    const end = access.trial_ends_at ? new Date(access.trial_ends_at).getTime() : null;
    return end !== null && Number.isFinite(end) && end <= Date.now();
  }
  return false;
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { user } = useAuth();
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const mainRef = useRef<HTMLElement | null>(null);
  const canAccess = canAccessPath(user, pathname);
  const companyAccessBlocked = isCompanyAccessBlocked(user);
  const trialDaysRemaining =
    user?.company_access?.status === "试用"
      ? getTrialDaysRemaining(user.company_access.trial_ends_at)
      : null;
  const currentHref = searchParams.toString() ? `${pathname}?${searchParams.toString()}` : pathname;

  useEffect(() => {
    setMobileSidebarOpen(false);
  }, [pathname]);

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

  return (
    <div className="relative flex h-screen overflow-hidden bg-[var(--color-canvas)]">
      {/* Desktop sidebar */}
      <div className="hidden md:flex md:flex-shrink-0">
        <Sidebar />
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

      <main ref={mainRef} className="relative min-w-0 flex-1 overflow-auto">
        {!mobileSidebarOpen ? (
          <button
            type="button"
            aria-label="打开导航菜单"
            onClick={() => setMobileSidebarOpen(true)}
            className="fixed bottom-6 left-4 z-30 inline-flex h-11 w-11 items-center justify-center rounded-full bg-[var(--color-ink)] text-white shadow-md transition-transform duration-[var(--duration-fast)] hover:scale-[1.03] active:scale-[0.97] md:hidden"
          >
            <Menu size={18} />
          </button>
        ) : null}

        {companyAccessBlocked ? (
          <CompanyAccessBlockedState />
        ) : canAccess ? (
          <div className="flex h-full flex-col">
            {trialDaysRemaining !== null ? <TrialBanner daysRemaining={trialDaysRemaining} /> : null}
            <WorkspaceTabs />
            {children}
          </div>
        ) : (
          <NoAccessState />
        )}
      </main>
    </div>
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
          试用已结束或公司账号已停用，请联系平台开通后继续使用。
        </p>
        <Link href={PRICING_PATH} className="btn-outline mt-6">
          查看订阅方案
        </Link>
      </div>
    </div>
  );
}

function TrialBanner({ daysRemaining }: { daysRemaining: number }) {
  const isEnded = daysRemaining <= 0;
  return (
    <div className="sticky top-0 z-20 border-b border-[var(--color-hairline)] bg-[var(--color-surface)]/90 backdrop-blur-md">
      <div className="flex flex-col gap-2 px-6 py-2.5 text-[13px] md:flex-row md:items-center md:justify-between md:px-10">
        <div className="flex items-center gap-2.5">
          <span className="dot-pulse text-[var(--color-accent)]" />
          <span className="text-[var(--color-ink)]">
            {isEnded ? (
              <>
                <span className="font-medium">免费试用已结束</span>
                <span className="ml-2 text-[var(--color-ink-muted)]">· 继续使用请联系开通正式套餐</span>
              </>
            ) : (
              <>
                免费试用剩余{" "}
                <span className="tabular-nums font-mono font-medium text-[var(--color-ink)]">
                  {daysRemaining}
                </span>{" "}
                天
                <span className="ml-2 text-[var(--color-ink-muted)]">· 试用期结束后部分模块将受限</span>
              </>
            )}
          </span>
        </div>
        <Link
          href={PRICING_PATH}
          className="group inline-flex items-center gap-1.5 self-start rounded-full px-3 py-1 text-[12px] font-medium text-[var(--color-accent)] transition-colors duration-[var(--duration-fast)] hover:text-[var(--color-accent-pressed)] md:self-auto"
        >
          查看订阅方案
          <span aria-hidden className="transition-transform duration-[var(--duration-fast)] group-hover:translate-x-0.5">
            →
          </span>
        </Link>
      </div>
    </div>
  );
}

function NoAccessState() {
  return (
    <div className="flex h-full items-center justify-center px-8">
      <div className="card-editorial max-w-md px-10 py-14 text-center">
        <div className="mx-auto mb-6 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--color-accent-wash)] text-[var(--color-accent)]">
          <Lock size={20} strokeWidth={1.6} />
        </div>
        <h1 className="text-[28px]">当前角色无权访问该模块</h1>
        <p className="mx-auto mt-3 max-w-xs text-[13.5px] leading-6 text-[var(--color-ink-muted)] text-balance">
          请联系超级管理员调整账号角色，或切换到拥有对应权限的账号继续操作。
        </p>
      </div>
    </div>
  );
}
