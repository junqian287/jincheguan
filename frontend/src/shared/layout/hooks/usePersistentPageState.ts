"use client";

import { useEffect, useMemo, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { useAuth } from "@/shared/auth";
import { buildUserStorageScope, scopedStorageKey } from "@/shared/lib/auth-scoped-storage";

const PAGE_STATE_PREFIX = "jincheguan.pageState.v1";

type InitialState<T> = T | (() => T);

function resolveInitialState<T>(initialState: InitialState<T>) {
  return typeof initialState === "function" ? (initialState as () => T)() : initialState;
}

function readStoredState<T>(storageKey: string, initialState: InitialState<T>) {
  const fallback = resolveInitialState(initialState);

  if (typeof window === "undefined") {
    return fallback;
  }

  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

export function usePersistentPageState<T>(
  key: string,
  initialState: InitialState<T>
): [T, Dispatch<SetStateAction<T>>] {
  const { user } = useAuth();
  const storageScope = buildUserStorageScope(user);
  const storageKey = useMemo(
    () => scopedStorageKey(PAGE_STATE_PREFIX, key, storageScope),
    [key, storageScope]
  );
  const initialStateRef = useRef(initialState);
  initialStateRef.current = initialState;

  const [state, setState] = useState<T>(() => resolveInitialState(initialState));
  const [loadedStorageKey, setLoadedStorageKey] = useState<string | null>(null);

  useEffect(() => {
    setState(readStoredState(storageKey, initialStateRef.current));
    setLoadedStorageKey(storageKey);
  }, [storageKey]);

  useEffect(() => {
    if (loadedStorageKey !== storageKey) return;

    try {
      const serialized = JSON.stringify(state);
      if (serialized === undefined) {
        window.localStorage.removeItem(storageKey);
        return;
      }
      window.localStorage.setItem(storageKey, serialized);
    } catch {
      // Local storage can be unavailable in private modes; page state should fail softly.
    }
  }, [loadedStorageKey, state, storageKey]);

  return [state, setState];
}

export function clearPersistentPageState(key: string) {
  if (typeof window === "undefined") return;
  try {
    const suffix = `.${key}`;
    for (let index = window.localStorage.length - 1; index >= 0; index -= 1) {
      const storageKey = window.localStorage.key(index);
      if (storageKey?.startsWith(`${PAGE_STATE_PREFIX}.`) && storageKey.endsWith(suffix)) {
        window.localStorage.removeItem(storageKey);
      }
    }
  } catch {
    // Ignore storage failures.
  }
}
