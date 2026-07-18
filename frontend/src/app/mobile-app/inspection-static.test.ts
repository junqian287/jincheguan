import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app inspection route uses the phone-first page", () => {
  const route = source("inspection/page.tsx");

  assert.match(route, /MobileInspectionPage/);
  assert.doesNotMatch(route, /features\/inspection\/pages|InspectionPage\s+from/);
  assert.doesNotMatch(route, /InspectionTaskDialog|AppShell|Sidebar/);
});

test("mobile inspection page uses real inspection hooks with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobileInspectionPage.tsx");
  const hook = source("../../features/inspection/hooks/useInspection.ts");

  assert.match(page, /usePendingInspectionVehicles\(pendingSearch,\s*canManageInspection\)/);
  assert.match(page, /useInspectionTasks\(canManageInspection\)/);
  assert.match(page, /usePlateVehicles\(plateSearch,\s*canManageInspection\)/);
  assert.match(page, /hasPermission\(user,\s*"inspection\.manage"\)/);
  assert.match(hook, /usePendingInspectionVehicles\(search:\s*string,\s*enabled = true\)/);
  assert.match(hook, /useInspectionTasks\(enabled = true\)/);
  assert.match(hook, /useInspectionTask\(id:\s*string \| null,\s*enabled = true\)/);
  assert.match(hook, /usePlateVehicles\(search:\s*string,\s*enabled = true\)/);
  assert.doesNotMatch(page, /features\/inspection\/pages|InspectionTaskDialog/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
