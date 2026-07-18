import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app reports route uses the phone-first page", () => {
  const route = source("reports/page.tsx");

  assert.match(route, /MobileReportsPage/);
  assert.doesNotMatch(route, /DashboardPage|ProfitPage/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile reports page uses real reporting hooks with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobileReportsPage.tsx");

  assert.match(page, /useDashboardOverview\(canViewDashboard\)/);
  assert.doesNotMatch(page, /useProfitSummary\(/);
  assert.match(page, /useProfitLines\(profitLineFilters,\s*canViewProfit\)/);
  assert.match(page, /hasAnyPermission\(user,\s*\["finance\.manage",\s*"profit\.view"\]\)/);
  assert.doesNotMatch(page, /DashboardPage|ProfitPage/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
  assert.doesNotMatch(page, /function Metric\b/);
});
