"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  fetchMe,
  login as loginRequest,
  logout as logoutRequest,
} from "@/shared/auth/api/auth";
import {
  DEFAULT_AUTHENTICATED_PATH,
  LOGIN_PATH,
} from "@/shared/auth/constants";
import { isPlatformHostname, PLATFORM_HOME_PATH } from "@/shared/platform/routing";
import type { LoginPayload } from "@/shared/auth/types/auth";
import type { User } from "@/shared/auth/types/user";

interface AuthContextValue {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (payload: LoginPayload, redirectTo?: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
  setUser: (user: User | null) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function resolveRedirectPath(redirectTo?: string, user?: Pick<User, "is_platform_admin"> | null) {
  if (redirectTo && redirectTo.startsWith("/") && !redirectTo.startsWith("//")) {
    return redirectTo;
  }
  if (typeof window !== "undefined" && isPlatformHostname(window.location.hostname)) {
    return PLATFORM_HOME_PATH;
  }
  if (user?.is_platform_admin) {
    return PLATFORM_HOME_PATH;
  }
  return DEFAULT_AUTHENTICATED_PATH;
}

export function AuthProvider({
  initialUser = null,
  autoRefresh = true,
  redirectOnForcedLogout = true,
  children,
}: {
  initialUser?: User | null;
  autoRefresh?: boolean;
  redirectOnForcedLogout?: boolean;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(initialUser);
  const [isLoading, setIsLoading] = useState(initialUser === null && autoRefresh);

  const refreshMe = useCallback(async () => {
    try {
      const currentUser = await fetchMe();
      setUser(currentUser);
    } catch {
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  const login = useCallback(async (payload: LoginPayload, redirectTo?: string) => {
    try {
      await logoutRequest();
    } catch {
      // Switching accounts should not keep an old session if the next login fails.
    }
    const result = await loginRequest(payload);
    setUser(result.user);
    router.replace(resolveRedirectPath(redirectTo, result.user));
  }, [router]);

  const logout = useCallback(async () => {
    try {
      await logoutRequest();
    } catch {
      // ignore logout request failure and clear local state anyway
    }
    setUser(null);
    router.replace(LOGIN_PATH);
  }, [router]);

  useEffect(() => {
    if (!autoRefresh || initialUser !== null) {
      setIsLoading(false);
      return;
    }
    void refreshMe();
  }, [autoRefresh, initialUser, refreshMe]);

  useEffect(() => {
    if (!redirectOnForcedLogout) {
      return;
    }
    function handleForcedLogout() {
      setUser(null);
      router.replace(LOGIN_PATH);
    }
    window.addEventListener("auth:logout", handleForcedLogout);
    return () => window.removeEventListener("auth:logout", handleForcedLogout);
  }, [redirectOnForcedLogout, router]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      isLoading,
      login,
      logout,
      refreshMe,
      setUser,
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
