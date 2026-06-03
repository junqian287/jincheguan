"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { LOGIN_PATH } from "@/shared/auth/constants";
import { useAuth } from "@/shared/auth/AuthProvider";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { isAuthenticated, isLoading } = useAuth();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace(LOGIN_PATH);
    }
  }, [isAuthenticated, isLoading, router]);

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-[var(--color-canvas)] text-sm text-[var(--color-ink-muted)]">
        正在加载登录状态...
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="flex h-screen items-center justify-center bg-[var(--color-canvas)] text-sm text-[var(--color-ink-muted)]">
        正在跳转登录页...
      </div>
    );
  }

  return <>{children}</>;
}
