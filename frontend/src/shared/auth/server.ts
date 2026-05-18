import { cookies } from "next/headers";
import { AUTH_TOKEN_COOKIE_KEY } from "@/shared/auth/constants";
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

export async function getServerSessionUser(): Promise<User | null> {
  const cookieStore = await cookies();
  const token = cookieStore.get(AUTH_TOKEN_COOKIE_KEY)?.value;
  if (!token) {
    return null;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
      method: "GET",
      headers: {
        Cookie: cookieStore.toString(),
      },
      cache: "no-store",
    });

    if (!res.ok) {
      const csrfToken = cookieStore.get(CSRF_COOKIE_NAME)?.value;
      const refreshHeaders: Record<string, string> = {
        Cookie: cookieStore.toString(),
      };
      if (csrfToken) {
        refreshHeaders[CSRF_HEADER_NAME] = csrfToken;
      }
      const refreshRes = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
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

    return (await res.json()) as User;
  } catch {
    return null;
  }
}

export async function hasServerSession() {
  return Boolean(await getServerSessionUser());
}
