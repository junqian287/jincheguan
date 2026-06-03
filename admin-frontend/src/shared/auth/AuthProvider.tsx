"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { fetchMe, login as loginRequest, logout as logoutRequest } from "@/shared/auth/api/auth";
import { DEFAULT_AUTHENTICATED_PATH, LOGIN_PATH } from "@/shared/auth/constants";
import type { LoginPayload } from "@/shared/auth/types/auth";
import type { User } from "@/shared/auth/types/user";

interface AuthContextValue {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (payload: LoginPayload, redirectTo?: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function resolveRedirectPath(redirectTo?: string) {
  if (redirectTo && redirectTo.startsWith("/") && !redirectTo.startsWith("//")) {
    return redirectTo;
  }
  return DEFAULT_AUTHENTICATED_PATH;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const clearLocalSession = useCallback(async () => {
    try {
      await logoutRequest();
    } catch {
      // Ignore logout cleanup failure; the local session still must be cleared.
    }
    setUser(null);
  }, []);

  const refreshMe = useCallback(async () => {
    try {
      const currentUser = await fetchMe();
      if (!currentUser.is_platform_admin) {
        await clearLocalSession();
        return;
      }
      setUser(currentUser);
    } catch {
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }, [clearLocalSession]);

  const login = useCallback(
    async (payload: LoginPayload, redirectTo?: string) => {
      if (user) {
        await clearLocalSession();
      }
      const result = await loginRequest(payload);
      if (!result.user.is_platform_admin) {
        await clearLocalSession();
        throw new Error("当前账号不是平台管理员，不能进入平台后台");
      }
      setUser(result.user);
      router.replace(resolveRedirectPath(redirectTo));
    },
    [clearLocalSession, router, user]
  );

  const logout = useCallback(async () => {
    await clearLocalSession();
    router.replace(LOGIN_PATH);
  }, [clearLocalSession, router]);

  useEffect(() => {
    if (pathname === LOGIN_PATH) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    void refreshMe();
  }, [pathname, refreshMe]);

  useEffect(() => {
    function handleForcedLogout() {
      setUser(null);
      router.replace(LOGIN_PATH);
    }
    window.addEventListener("auth:logout", handleForcedLogout);
    return () => window.removeEventListener("auth:logout", handleForcedLogout);
  }, [router]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      isLoading,
      login,
      logout,
      refreshMe,
    }),
    [user, isLoading, login, logout, refreshMe]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return context;
}
