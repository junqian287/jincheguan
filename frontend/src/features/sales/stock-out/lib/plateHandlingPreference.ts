"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { User } from "@/shared/auth/types/user";
import { buildUserStorageScope, scopedStorageKey } from "@/shared/lib/auth-scoped-storage";

export const STOCK_OUT_PLATE_HANDLING_STORAGE_PREFIX = "jincheguan.stockOut.plateHandling.v1";
const STOCK_OUT_PLATE_HANDLING_CHANGED_EVENT = "jincheguan:stock-out-plate-handling-changed";

type PreferenceUser = Pick<User, "company_id" | "id"> | null | undefined;

export function getStockOutPlateHandlingPreferenceKey(scope: string) {
  return scopedStorageKey(STOCK_OUT_PLATE_HANDLING_STORAGE_PREFIX, "enabled", scope);
}

export function getStockOutPlateHandlingPreference(
  scope: string,
  storage: Storage | undefined = globalThis.localStorage,
) {
  if (!storage) return true;
  try {
    return storage.getItem(getStockOutPlateHandlingPreferenceKey(scope)) !== "false";
  } catch {
    return true;
  }
}

export function setStockOutPlateHandlingPreference(
  scope: string,
  enabled: boolean,
  storage: Storage | undefined = globalThis.localStorage,
) {
  if (!storage) return;
  try {
    storage.setItem(getStockOutPlateHandlingPreferenceKey(scope), enabled ? "true" : "false");
  } catch {
    return;
  }

  if (typeof window !== "undefined" && storage === window.localStorage) {
    window.dispatchEvent(
      new CustomEvent(STOCK_OUT_PLATE_HANDLING_CHANGED_EVENT, {
        detail: { scope, enabled },
      })
    );
  }
}

export function useStockOutPlateHandlingPreference(user: PreferenceUser) {
  const scope = useMemo(
    () => buildUserStorageScope(user),
    [user]
  );
  const [enabled, setEnabledState] = useState(() =>
    getStockOutPlateHandlingPreference(scope)
  );

  useEffect(() => {
    setEnabledState(getStockOutPlateHandlingPreference(scope));
    if (typeof window === "undefined") return;

    function handlePreferenceChange(event: Event) {
      const detail = (event as CustomEvent<{ scope?: string; enabled?: boolean }>).detail;
      if (detail?.scope && detail.scope !== scope) return;
      setEnabledState(getStockOutPlateHandlingPreference(scope));
    }

    function handleStorageChange(event: StorageEvent) {
      if (event.key !== getStockOutPlateHandlingPreferenceKey(scope)) return;
      setEnabledState(event.newValue !== "false");
    }

    window.addEventListener(STOCK_OUT_PLATE_HANDLING_CHANGED_EVENT, handlePreferenceChange);
    window.addEventListener("storage", handleStorageChange);
    return () => {
      window.removeEventListener(STOCK_OUT_PLATE_HANDLING_CHANGED_EVENT, handlePreferenceChange);
      window.removeEventListener("storage", handleStorageChange);
    };
  }, [scope]);

  const setEnabled = useCallback(
    (nextEnabled: boolean) => {
      setEnabledState(nextEnabled);
      setStockOutPlateHandlingPreference(scope, nextEnabled);
    },
    [scope]
  );

  return [enabled, setEnabled] as const;
}
