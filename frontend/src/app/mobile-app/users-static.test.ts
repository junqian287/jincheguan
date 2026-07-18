import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app users route uses the phone-first page", () => {
  const route = source("settings/users/page.tsx");

  assert.match(route, /MobileUsersPage/);
  assert.doesNotMatch(route, /SystemUsersPage/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile users page uses real user hook with permission-gated query", () => {
  const page = source("../../features/mobile-app/pages/MobileUsersPage.tsx");

  assert.match(page, /useUsers\(search,\s*canManageUsers\)/);
  assert.match(page, /hasPermission\(user,\s*"users\.manage"\)/);
  assert.match(page, /permissions/);
  assert.doesNotMatch(page, /SystemUsersPage/);
  assert.doesNotMatch(page, /useCreateUser|useUpdateUser|useResetUserPassword/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
