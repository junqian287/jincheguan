"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { login as loginRequest, fetchMe, logout as logoutRequest } from "@/lib/api/auth";
import { getStoredToken, setStoredToken } from "@/lib/api/client";
import type { LoginPayload } from "@/types/auth";
import type { User } from "@/types/user";

interface AuthContextValue {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (payload: LoginPayload) => Promise<void>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
  setUser: (user: User | null) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const PUBLIC_PATHS = new Set(["/", "/login"]);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  async function refreshMe() {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setIsLoading(false);
      return;
    }
    try {
      const currentUser = await fetchMe();
      setUser(currentUser);
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }

  async function login(payload: LoginPayload) {
    const result = await loginRequest(payload);
    setStoredToken(result.access_token);
    setUser(result.user);
    router.replace("/inventory");
  }

  async function logout() {
    try {
      await logoutRequest();
    } catch {
      // ignore logout request failure and clear local state anyway
    }
    setStoredToken(null);
    setUser(null);
    router.replace("/login");
  }

  useEffect(() => {
    void refreshMe();
  }, []);

  useEffect(() => {
    function handleForcedLogout() {
      setUser(null);
      router.replace("/login");
    }
    window.addEventListener("auth:logout", handleForcedLogout);
    return () => window.removeEventListener("auth:logout", handleForcedLogout);
  }, [router]);

  useEffect(() => {
    if (isLoading) return;
    const isPublicPath = PUBLIC_PATHS.has(pathname);
    if (!user && !isPublicPath) {
      router.replace("/login");
      return;
    }
    if (user && pathname === "/login") {
      router.replace("/inventory");
    }
  }, [isLoading, pathname, router, user]);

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
    [user, isLoading]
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
