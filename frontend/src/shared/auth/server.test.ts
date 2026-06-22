import test from "node:test";
import assert from "node:assert/strict";

import { getServerSessionUserFromCookieHeader } from "./server";
import type { User } from "./types/user";

const testUser = {
  id: "user-1",
  tenant_id: null,
  company_id: "company-1",
  company_name: "测试公司",
  username: "demo",
  phone: null,
  real_name: "测试用户",
  role: "店长",
  is_company_admin: false,
  is_platform_admin: false,
  permissions: ["sales.manage"],
  status: "启用",
  company_access: null,
  avatar_url: null,
  last_login_at: null,
  trial_started_at: null,
  trial_ends_at: null,
  created_at: "2026-06-11T00:00:00Z",
  updated_at: "2026-06-11T00:00:00Z",
} satisfies User;

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

test("server session refreshes when access cookie is absent but refresh cookie exists", async () => {
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  const fetcher = (async (input: Parameters<typeof fetch>[0], init?: Parameters<typeof fetch>[1]) => {
    calls.push({ url: String(input), init });
    return jsonResponse({ user: testUser });
  }) as typeof fetch;

  const user = await getServerSessionUserFromCookieHeader(
    "ev_erp_refresh_token=refresh-token; ev_erp_csrf_token=csrf-token",
    "csrf-token",
    fetcher
  );

  assert.deepEqual(user, testUser);
  assert.equal(calls.length, 1);
  assert.match(calls[0].url, /\/api\/v1\/auth\/refresh$/);
  assert.equal(calls[0].init?.method, "POST");
  assert.deepEqual(calls[0].init?.headers, {
    Cookie: "ev_erp_refresh_token=refresh-token; ev_erp_csrf_token=csrf-token",
    "X-CSRF-Token": "csrf-token",
  });
});

test("server session falls back to refresh when access cookie is rejected", async () => {
  const calls: string[] = [];
  const fetcher = (async (input: Parameters<typeof fetch>[0]) => {
    const url = String(input);
    calls.push(url);
    if (url.endsWith("/api/v1/auth/me")) {
      return jsonResponse({ detail: "Could not validate credentials" }, 401);
    }
    return jsonResponse({ user: testUser });
  }) as typeof fetch;

  const user = await getServerSessionUserFromCookieHeader(
    "ev_erp_access_token=expired-token; ev_erp_refresh_token=refresh-token",
    undefined,
    fetcher
  );

  assert.deepEqual(user, testUser);
  assert.equal(calls.length, 2);
  assert.match(calls[0], /\/api\/v1\/auth\/me$/);
  assert.match(calls[1], /\/api\/v1\/auth\/refresh$/);
});

test("server session skips backend calls when no auth cookies exist", async () => {
  let called = false;
  const fetcher = (async () => {
    called = true;
    return jsonResponse({});
  }) as typeof fetch;

  const user = await getServerSessionUserFromCookieHeader("theme=light", undefined, fetcher);

  assert.equal(user, null);
  assert.equal(called, false);
});
