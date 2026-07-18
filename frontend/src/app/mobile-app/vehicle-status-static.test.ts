import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app vehicle status route uses the phone-first page", () => {
  const route = source("vehicle-status/page.tsx");

  assert.match(route, /MobileVehicleStatusPage/);
  assert.doesNotMatch(route, /features\/vehicle-status\/pages|VehicleStatusPage\s+from/);
  assert.doesNotMatch(route, /VehicleStatusActionDrawer|AppShell|Sidebar/);
});

test("mobile vehicle status page uses real status hook with permission-gated query", () => {
  const page = source("../../features/mobile-app/pages/MobileVehicleStatusPage.tsx");
  const hook = source("../../features/vehicle-status/hooks/useVehicleStatus.ts");

  assert.match(page, /useVehicleStatus\(vehicleStatusFilters,\s*canManageVehicleStatus\)/);
  assert.match(page, /hasPermission\(user,\s*"sales\.manage"\)/);
  assert.match(hook, /useVehicleStatus\(filters:\s*VehicleStatusFilters,\s*enabled = true\)/);
  assert.doesNotMatch(page, /features\/vehicle-status\/pages|VehicleStatusActionDrawer/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
