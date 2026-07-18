import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app audit route uses the phone-first page", () => {
  const route = source("settings/audit/page.tsx");

  assert.match(route, /MobileAuditPage/);
  assert.doesNotMatch(route, /AuditLogsPage/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile audit page uses real audit hook with permission-gated query", () => {
  const page = source("../../features/mobile-app/pages/MobileAuditPage.tsx");

  assert.match(page, /useAuditLogs\(filters,\s*canViewAudit\)/);
  assert.match(page, /hasPermission\(user,\s*"audit\.view"\)/);
  assert.match(page, /resource_type/);
  assert.match(page, /action/);
  assert.doesNotMatch(page, /AuditLogsPage/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
