import axios, { AxiosHeaders, type AxiosRequestConfig } from "axios";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL?.trim() || "";
const CSRF_COOKIE_NAME = "ev_erp_csrf_token";
const CSRF_HEADER_NAME = "X-CSRF-Token";
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function buildApiUrl(path: string): string {
  if (!API_BASE_URL) return path;
  return new URL(path, API_BASE_URL).toString();
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 15000,
  withCredentials: true,
});

function createIdempotencyKey(scope: string): string {
  const normalizedScope = scope.trim().replace(/[^a-zA-Z0-9:-]+/g, "-") || "mutation";
  const randomPart =
    typeof globalThis !== "undefined" && typeof globalThis.crypto?.randomUUID === "function"
      ? globalThis.crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return `${normalizedScope}-${randomPart}`;
}

export function withIdempotency(
  scope: string,
  config: AxiosRequestConfig = {}
): AxiosRequestConfig {
  return {
    ...config,
    headers: {
      ...(config.headers as Record<string, string> | undefined),
      "Idempotency-Key": createIdempotencyKey(scope),
    },
  };
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${name}=`;
  const item = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix));
  if (!item) return null;
  return decodeURIComponent(item.slice(prefix.length));
}

export function getCsrfToken(): string | null {
  return readCookie(CSRF_COOKIE_NAME);
}

export function buildAuthHeaders(headers?: HeadersInit): Headers {
  const nextHeaders = new Headers(headers);
  const csrfToken = getCsrfToken();
  if (csrfToken) {
    nextHeaders.set(CSRF_HEADER_NAME, csrfToken);
  }
  return nextHeaders;
}

function normalizeErrorDetail(detail: unknown): string | null {
  if (!detail) return null;
  if (typeof detail === "string") return detail;

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const record = item as Record<string, unknown>;
          const message = typeof record.msg === "string" ? record.msg : null;
          const loc = Array.isArray(record.loc)
            ? record.loc.filter((part) => typeof part === "string" || typeof part === "number").join(".")
            : null;
          if (message && loc) {
            return `${loc}: ${message}`;
          }
          return message;
        }
        return null;
      })
      .filter((item): item is string => Boolean(item));

    return messages.length > 0 ? messages.join("；") : null;
  }

  if (typeof detail === "object") {
    const record = detail as Record<string, unknown>;
    if (typeof record.message === "string") return record.message;
    if (typeof record.error === "string") return record.error;
  }

  return null;
}

function normalizeStatusError(status?: number): string | null {
  if (!status) return null;
  if (status >= 500) return "服务器内部错误，请稍后重试";
  return null;
}

function normalizeTransportError(err: unknown): string | null {
  if (!err || typeof err !== "object") return null;
  const record = err as { code?: unknown; message?: unknown; response?: unknown };
  if (record.response) return null;
  if (record.code === "ECONNABORTED") {
    return "请求超时，请稍后重试";
  }
  if (record.message === "Network Error") {
    return "无法连接服务器，请确认后端服务已启动";
  }
  return null;
}

let isClearingServerSession = false;
let refreshServerSessionPromise: Promise<boolean> | null = null;

async function clearServerSession() {
  if (typeof window === "undefined" || isClearingServerSession) return;
  isClearingServerSession = true;
  try {
    await fetch(buildApiUrl("/api/v1/auth/logout"), {
      method: "POST",
      credentials: "include",
      headers: buildAuthHeaders(),
    });
  } catch {
    // ignore cleanup failure and still force local logout
  } finally {
    isClearingServerSession = false;
  }
}

async function refreshServerSession(): Promise<boolean> {
  if (typeof window === "undefined") return false;
  if (!refreshServerSessionPromise) {
    refreshServerSessionPromise = fetch(buildApiUrl("/api/v1/auth/refresh"), {
      method: "POST",
      credentials: "include",
      headers: buildAuthHeaders(),
    })
      .then((res) => res.ok)
      .catch(() => false)
      .finally(() => {
        refreshServerSessionPromise = null;
      });
  }
  return refreshServerSessionPromise;
}

apiClient.interceptors.request.use((config) => {
  const method = (config.method ?? "get").toUpperCase();
  const csrfToken = getCsrfToken();
  if (csrfToken && UNSAFE_METHODS.has(method)) {
    const headers = AxiosHeaders.from(config.headers);
    headers.set(CSRF_HEADER_NAME, csrfToken);
    config.headers = headers;
  }
  return config;
});

apiClient.interceptors.response.use(
  (res) => res,
  async (err) => {
    const originalConfig = err.config as (AxiosRequestConfig & { _authRetry?: boolean }) | undefined;
    const requestUrl = String(originalConfig?.url ?? "");
    if (
      err.response?.status === 401 &&
      typeof window !== "undefined" &&
      originalConfig &&
      !originalConfig._authRetry &&
      !requestUrl.includes("/auth/login") &&
      !requestUrl.includes("/auth/refresh")
    ) {
      originalConfig._authRetry = true;
      const refreshed = await refreshServerSession();
      if (refreshed) {
        return apiClient(originalConfig);
      }
    }

    if (err.response?.status === 401 && typeof window !== "undefined") {
      void clearServerSession();
      window.dispatchEvent(new Event("auth:logout"));
    }
    const message =
      normalizeErrorDetail(err.response?.data?.detail) ??
      normalizeStatusError(err.response?.status) ??
      normalizeTransportError(err) ??
      "请求失败，请稍后重试";
    return Promise.reject(new Error(message));
  }
);
