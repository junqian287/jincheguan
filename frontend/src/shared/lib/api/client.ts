import axios, { type AxiosRequestConfig } from "axios";

export const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8001",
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

export function buildAuthHeaders(headers?: HeadersInit): Headers {
  return new Headers(headers);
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

async function clearServerSession() {
  if (typeof window === "undefined" || isClearingServerSession) return;
  isClearingServerSession = true;
  try {
    const logoutUrl = new URL(
      "/api/v1/auth/logout",
      apiClient.defaults.baseURL ?? window.location.origin
    ).toString();
    await fetch(logoutUrl, { method: "POST", credentials: "include" });
  } catch {
    // ignore cleanup failure and still force local logout
  } finally {
    isClearingServerSession = false;
  }
}

apiClient.interceptors.response.use(
  (res) => res,
  (err) => {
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
