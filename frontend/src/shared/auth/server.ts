import { cookies } from "next/headers";
import { AUTH_REFRESH_COOKIE_KEY, AUTH_TOKEN_COOKIE_KEY } from "@/shared/auth/constants";
import type { User } from "@/shared/auth/types/user";

const CSRF_COOKIE_NAME = "ev_erp_csrf_token";
const CSRF_HEADER_NAME = "X-CSRF-Token";

function firstNonEmpty(...values: Array<string | undefined>) {
  return values.find((value) => value?.trim())?.trim();
}

const API_BASE_URL =
  firstNonEmpty(
    process.env.INTERNAL_API_BASE_URL,
    process.env.SERVER_API_BASE_URL,
    process.env.NEXT_PUBLIC_API_BASE_URL
  ) ?? "http://localhost:8001";

type ServerFetch = typeof fetch;

function cookieHeaderHas(cookieHeader: string, name: string) {
  const prefix = `${name}=`;
  return cookieHeader
    .split(";")
    .map((part) => part.trim())
    .some((part) => part.startsWith(prefix));
}

async function refreshSessionUser(
  cookieHeader: string,
  csrfToken: string | undefined,
  fetcher: ServerFetch
): Promise<User | null> {
  const refreshHeaders: Record<string, string> = {
    Cookie: cookieHeader,
  };
  if (csrfToken) {
    refreshHeaders[CSRF_HEADER_NAME] = csrfToken;
  }
  const refreshRes = await fetcher(`${API_BASE_URL}/api/v1/auth/refresh`, {
    method: "POST",
    headers: refreshHeaders,
    cache: "no-store",
  });
  if (!refreshRes.ok) {
    return null;
  }
  const refreshed = (await refreshRes.json()) as { user?: User };
  return refreshed.user ?? null;
}

export async function getServerSessionUserFromCookieHeader(
  cookieHeader: string,
  csrfToken?: string,
  fetcher: ServerFetch = fetch
): Promise<User | null> {
  const hasAccessToken = cookieHeaderHas(cookieHeader, AUTH_TOKEN_COOKIE_KEY);
  const hasRefreshToken = cookieHeaderHas(cookieHeader, AUTH_REFRESH_COOKIE_KEY);
  if (!hasAccessToken && !hasRefreshToken) {
    return null;
  }

  try {
    if (hasAccessToken) {
      const res = await fetcher(`${API_BASE_URL}/api/v1/auth/me`, {
        method: "GET",
        headers: {
          Cookie: cookieHeader,
        },
        cache: "no-store",
      });

      if (res.ok) {
        return (await res.json()) as User;
      }

      if (!hasRefreshToken) {
        return null;
      }
    }

    return await refreshSessionUser(cookieHeader, csrfToken, fetcher);
  } catch {
    return null;
  }
}

export async function getServerSessionUser(): Promise<User | null> {
  const cookieStore = await cookies();
  return getServerSessionUserFromCookieHeader(
    cookieStore.toString(),
    cookieStore.get(CSRF_COOKIE_NAME)?.value
  );
}

export async function hasServerSession() {
  return Boolean(await getServerSessionUser());
}
