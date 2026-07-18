"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/shared/auth";
import { LOGIN_PATH } from "@/shared/auth/constants";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { isLoading, isAuthenticated } = useAuth();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      const nextPath = `${window.location.pathname}${window.location.search}`;
      router.replace(`${LOGIN_PATH}?next=${encodeURIComponent(nextPath)}`);
    }
  }, [isAuthenticated, isLoading, router]);

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-[var(--color-canvas)] text-sm tracking-[0.02em] text-[var(--color-ink-muted)]">
        正在加载登录状态…
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="flex h-screen items-center justify-center bg-[var(--color-canvas)] text-sm tracking-[0.02em] text-[var(--color-ink-muted)]">
        正在跳转登录页…
      </div>
    );
  }

  return <>{children}</>;
}
