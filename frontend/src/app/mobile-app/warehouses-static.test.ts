import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app warehouses route uses the phone-first page", () => {
  const route = source("settings/warehouses/page.tsx");

  assert.match(route, /MobileWarehousesPage/);
  assert.doesNotMatch(route, /WarehouseManagementPage/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile warehouses page uses real warehouse hooks with permission-gated query", () => {
  const page = source("../../features/mobile-app/pages/MobileWarehousesPage.tsx");

  assert.match(page, /useWarehouses\(search,\s*canManageWarehouses\)/);
  assert.match(page, /useCreateWarehouse/);
  assert.match(page, /useUpdateWarehouse/);
  assert.match(page, /hasPermission\(user,\s*"warehouses\.manage"\)/);
  assert.doesNotMatch(page, /WarehouseManagementPage/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
